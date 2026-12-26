import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const browser = await chromium.launch()
try {
  const base = process.env.PUBLIC_URL || 'http://127.0.0.1:10000'
  const page = await browser.newPage()
  const errors = []
  page.on('pageerror', err => errors.push(err.message))
  const click = name => page.getByRole('button',{name,exact:true}).click()
  await page.goto(base)
  await click('Try live demo')
  await page.locator('article').getByText(/42703/).waitFor()
  await click('Hypotheses')
  await page.getByText('Missing database column').waitFor()
  await click('Validate repair')
  await page.getByText(/PostgreSQL temporary table/).waitFor()
  await click('Approve in demo')
  await click('Confirm approval')
  await page.getByText('Approved in this demo').waitFor()
  await page.reload()
  await click('Activity')
  await page.getByText(/3 · approved/).waitFor()
  const next = await browser.newPage({viewport:{width:375,height:812}})
  await next.goto(base)
  await next.getByRole('button',{name:'Try live demo'}).waitFor()
  assert.equal(await next.locator('.runs button').count(),0)
  assert.ok(await next.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await next.getByRole('button',{name:/Dependency change/}).click()
  await next.getByRole('button',{name:'Try live demo'}).click()
  await next.locator('article').getByText(/SKU validator failed/).waitFor()
  await next.getByRole('button',{name:'Validate repair'}).click()
  await next.getByText(/Valid SKU accepted/).waitFor()
  assert.deepEqual(errors,[])
  console.log('Public demo passed in two isolated browser contexts')
} finally {
  await browser.close()
}
