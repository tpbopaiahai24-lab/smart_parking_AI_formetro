// Opens every page in Microsoft Edge (Windows) or Chrome and fails on any browser error.
const { chromium } = require('playwright-core')
const fs = require('fs')
;(async () => {
  const browser = await chromium.launch({ channel: process.platform === 'win32' ? 'msedge' : 'chrome' })
  const page = await browser.newPage({ viewport: { width: 1360, height: 860 } })
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', m => { if (m.type() === 'error') errors.push(page.url() + ' ' + m.text()) })
  fs.mkdirSync('ui-screens', { recursive: true })
  const open = async path => { await page.goto('http://localhost:5173' + path); await page.waitForTimeout(2500) }
  for (const path of ['/', '/parking-map', '/gate', '/live-parking', '/cctv-cameras', '/recordings', '/analytics', '/data-import', '/demand-prediction', '/recommendations', '/research']) {
    await open(path)
    if (!await page.locator('h1').count()) errors.push(path + ' has no heading')
    await page.screenshot({ path: 'ui-screens/' + (path.slice(1) || 'overview') + '.png' })
  }
  await open('/')
  if (!await page.getByText('API online').count()) errors.push('The website cannot reach the API')
  if (!await page.getByText('DEMO Metro Station').count()) errors.push('Demo data is not shown')
  await browser.close()
  console.log(errors.length ? errors.join('\n') : 'ALL PAGES OK')
  process.exit(errors.length ? 1 : 0)
})()
