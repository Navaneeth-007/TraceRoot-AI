import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { setTimeout as wait } from 'node:timers/promises'
import { JSDOM } from 'jsdom'

async function until(condition) {
  for (let tick = 0; tick < 150; tick++) {
    if (condition()) return
    await wait(10)
  }
  assert.fail('Dashboard did not reach expected state: ' + document.body.textContent)
}

test('production bundle handles empty, replay, selection, copy and offline states', async () => {
  const html = readFileSync('dist/index.html', 'utf8')
  const { window } = new JSDOM(html, {url: 'http://localhost/'})
  const { document } = window
  Object.assign(globalThis, { window, document, MutationObserver: window.MutationObserver })
  let copied = ''
  Object.defineProperty(globalThis.navigator, 'clipboard', {value: {writeText: async s => { copied = s }}})
  const records = []
  let offline = false
  globalThis.fetch = async (path, { method }) => {
    if (offline) throw new TypeError('offline')
    if (method === 'POST' && path === '/api/demo') {
      const item = {
        id: crypto.randomUUID(), title: 'Order creation failed', service: 'orders-api',
        events: [], hypotheses: [], created_at: new Date().toISOString(), status: 'OPEN',
        investigation: { finding: 'Missing orders.discount_code', evidence: [{ source: 'PostgreSQL', value: '42703' }] }
      }
      records.unshift(item)
      return Response.json(item, { status: 201 })
    }
    return Response.json(path === '/api/incidents' ? records : records.find(r => path.endsWith(r.id)))
  }
  await import('../dist' + document.querySelector('script').getAttribute('src'))
  const has = text => document.body.textContent.includes(text)
  const click = selector => document.querySelector(selector).click()
  await until(() => has('No runs yet'))
  click('.primary')
  await until(() => has('42703'))
  click('.primary')
  await until(() => document.querySelectorAll('.runs button').length === 2)
  click('.runs button:last-child')
  await until(() => document.querySelector('article').textContent.includes(records[1].id.slice(0,8)))
  click('article button')
  await until(() => has('Copied'))
  assert.deepEqual(JSON.parse(copied), records[1])
  offline = true
  click('[aria-label="Refresh runs"]')
  await until(() => has('Cannot reach the API'))
  assert.ok(has('42703'))
  offline = false
  click('[aria-label="Refresh runs"]')
  await until(() => !document.querySelector('[role=alert]') && !document.querySelector('.primary').disabled)
  window.close()
})
