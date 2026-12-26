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
  const click = name => page.getByRole('button', { name, exact: true }).click()
  await click('Hypotheses')
  await page.getByText('Missing database column').waitFor()
  await page.getByRole('button', { name: /Removed Pydantic keyword/ }).click()
  await page.getByText(/Missing evidence/).waitFor()
  assert.equal(await page.locator('article dd').count(), 1)
  await page.getByRole('button', { name: /Missing database column/ }).click()
  assert.equal(await page.locator('article dd').count(), 4)
  await click('Validate repair')
  await page.getByText(/Discount persisted/).waitFor()
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await click('Approve for draft')
  await click('Cancel')
  await click('Reject patch')
  await click('Confirm rejection')
  await page.getByText(/Patch rejected/).waitFor()
  await click('Activity')
  await page.getByText(/3 · rejected/).waitFor()
  for (const scenario of ['dependency', 'configuration']) {
    await page.getByLabel('Demo scenario').selectOption(scenario)
    await click('Run ' + scenario + ' demo')
    await page.locator('article').getByText(scenario === 'dependency' ? /SKU validator failed/ : /Checkout timeout rejected/).waitFor()
    await click('Validate repair')
    await page.getByText('Risk and rollback').waitFor()
    await page.getByText('Source fingerprints').click()
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  }
  assert.deepEqual(errors, [])
  console.log('Browser replay and reload passed for', id)
} finally {
  await browser.close()
}
