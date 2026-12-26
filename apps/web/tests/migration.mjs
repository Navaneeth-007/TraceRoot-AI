// Read PostgreSQL DDL emitted by Alembic on stdin. No external server required.
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { PGlite } from '@electric-sql/pglite'

const db = new PGlite()
try {
  await db.exec(readFileSync(0, 'utf8'))
  const version = (await db.query('SELECT version_num FROM alembic_version')).rows[0].version_num
  await assert.rejects(db.exec("INSERT INTO investigations VALUES ('absent', 'test', '[]')"), { code: '23503' })
  await db.exec("INSERT INTO incidents (id, created_at, title, status, service) VALUES ('check', now(), 'test', 'OPEN', 'orders-api')")
  await db.exec(`INSERT INTO investigations VALUES ('check', 'test', '[{"source":"check"}]')`)
  const result = await db.query('SELECT evidence FROM incidents JOIN investigations ON id = incident_id')
  assert.deepEqual(result.rows[0].evidence, [{source: 'check'}])
  console.log('PostgreSQL DDL, foreign key and JSON round trip passed in PGlite at', version)
} finally {
  await db.close()
}
