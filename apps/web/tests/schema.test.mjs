import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { PGlite } from '@electric-sql/pglite'

const read = name => readFileSync(new URL('../../../fixtures/schema-regression/' + name, import.meta.url), 'utf8')

test('same insert fails on the shipped schema and works on the corrected control', async () => {
  const db = new PGlite()
  try {
    const order = JSON.parse(read('order.json'))
    const sql = read('insert_order.sql').replace(':customer_id', '$1').replace(':discount_code', '$2')
    const submit = () => db.query(sql, [order.customer_id, order.discount_code])
    await db.exec(read('001_orders.sql'))
    await assert.rejects(submit(), { code: '42703', message: /discount_code/ })
    await db.exec(read('001_orders.sql'))
    await assert.rejects(submit(), { code: '42703' })
    await db.exec('ALTER TABLE demo.orders ADD COLUMN discount_code text')
    assert.equal((await submit()).rows.length, 1)
    assert.equal((await db.query('SELECT discount_code FROM demo.orders')).rows[0].discount_code, order.discount_code)
  } finally {
    await db.close()
  }
})
