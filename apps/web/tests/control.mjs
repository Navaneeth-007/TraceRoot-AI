import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { PGlite } from '@electric-sql/pglite'

const { apply, revert } = JSON.parse(readFileSync(0,'utf8'))
const read = name => readFileSync('fixtures/schema-regression/' + name, 'utf8')
const db = new PGlite()
try {
  const {customer_id, discount_code} = JSON.parse(read('order.json'))
  await db.exec(read('001_orders.sql'))
  const insert = read('insert_order.sql').replace(':customer_id','$1').replace(':discount_code','$2')
  const submit = () => db.query(insert, [customer_id,discount_code])
  await assert.rejects(submit(), {code:'42703'})
  await db.exec(apply)
  const {rows} = await submit()
  assert.equal((await db.query('SELECT discount_code FROM demo.orders WHERE id=$1',[rows[0].id])).rows[0].discount_code, discount_code)
  await db.exec(revert)
  await assert.rejects(submit(), {code:'42703'})
  console.log('Candidate Alembic upgrade and downgrade passed in a disposable PostgreSQL instance')
} finally {
  await db.close()
}
