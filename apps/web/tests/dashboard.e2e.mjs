import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const browser = await chromium.launch()
try {
  const page = await browser.newPage()
  const errors = []
  page.on('pageerror', err => errors.push(err.message))
  await page.goto(process.env.WEB_URL || 'http://127.0.0.1:5173')
  const saved = page.waitForResponse(r => r.url().endsWith('/api/demo'))
  await page.getByRole('button', { name: 'Run schema demo' }).click()
  const response = await saved
  assert.equal(response.status(), 201)
  const { id } = await response.json()
  await page.locator('article').getByText(/42703/).waitFor()
  await page.reload()
  await page.locator('article').getByText('#' + id.slice(0,8)).waitFor()
  await page.locator('article').getByText(/expects orders.discount_code/).waitFor()
  await page.setViewportSize({ width: 375, height: 812 })
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  assert.deepEqual(errors, [])
  console.log('Browser replay and reload passed for', id)
} finally {
  await browser.close()
}
