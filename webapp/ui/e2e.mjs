import { chromium } from 'playwright'

const API_URL = process.env.PITWALL_URL || 'http://127.0.0.1:8000'

async function main() {
  const browser = await chromium.launch({ headless: true })
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 } })

  try {
    // 0. Home screen -> footer present -> Select a Grand Prix
    await page.goto(API_URL, { waitUntil: 'networkidle' })
    await page.waitForSelector('.home-screen')
    const homeFooter = await page.locator('.site-footer').innerText()
    if (!homeFooter.includes('Unofficial fan project')) {
      throw new Error('Missing footer disclaimer on Home')
    }
    await page.click('button:has-text("Select a Grand Prix")')

    // 1. Race picker: Home hero car must be unmounted, only 10 ready races shown
    await page.waitForSelector('.race-card.ready')
    const heroCarCount = await page.locator('.home-car-stage').count()
    if (heroCarCount !== 0) {
      throw new Error(`Expected HomeHeroCar to unmount after leaving Home, found ${heroCarCount}`)
    }
    const cardCount = await page.locator('.race-card').count()
    if (cardCount !== 10) {
      throw new Error(`Expected 10 replay-ready race cards, got ${cardCount}`)
    }
    const austinCard = page.locator('.race-card.ready', { hasText: '2025' }).first()
    await austinCard.click()

    // 2. Pick driver (VER selected by default) -> Start replay
    await page.waitForSelector('.driver-card.selected')
    await page.click('.btn-primary')
    await page.waitForSelector('.track-canvas')

    // 3. Replay runs -> seek to lap 25 (~2560s) -> pause -> Ask PITWALL
    await page.waitForTimeout(400)
    await page.locator('.scrubber-input').fill('2560000')
    await page.locator('.scrubber-input').dispatchEvent('change')
    await page.click('.btn-play')
    await page.waitForSelector('.btn-ask:not([disabled])')
    await page.click('.btn-ask')
    await page.waitForSelector('.option-row')

    // 4. Pick top option -> Run this strategy -> Result overlay appears
    await page.click('.strategy-modal .btn-primary')
    await page.waitForSelector('.strategy-banner')
    await page.click('button:has-text("Result")')
    await page.waitForSelector('.result-modal')
    const disclaimer = await page.locator('.honesty-disclaimer').innerText()
    if (!disclaimer.includes('This is a model projection, not a prediction')) {
      throw new Error('Missing honesty disclaimer on ResultOverlay')
    }

    // 5. Try another strategy -> Run the real strategy -> delta 0.0s
    await page.click('button:has-text("Try another strategy")')
    await page.waitForSelector('.strategy-modal')
    await page.click('button:has-text("Run the real strategy")')
    await page.waitForSelector('.strategy-banner')
    await page.click('button:has-text("Result")')
    await page.waitForSelector('.result-modal')
    const realDeltaText = await page.locator('.delta-box', { hasText: 'TIME DELTA VS REAL' }).innerText()
    if (!realDeltaText.includes('+0.0s')) {
      throw new Error(`Expected +0.0s delta for real strategy, got: ${realDeltaText}`)
    }

    console.log('Playwright E2E smoke test PASSED (Home -> 3D unmounted -> 10 races -> strategy -> real-strategy 0.0s)')
  } finally {
    await browser.close()
  }
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
