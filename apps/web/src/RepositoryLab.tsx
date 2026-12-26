import { useState } from 'react'
import { live, sessionKey } from './api'

type Citation = { path: string; line: number; excerpt: string; sha256: string }
type Finding = {
  revision: string; table: string; missing: string; finding: string
  insert_columns: string[]; schema_columns: string[]
  writer: Citation; schema: Citation; patch?: string; validation?: string
}
type Input = { repository: string; error: string; revision?: string; column_type: string; files?: string[] }

async function submit(action: 'analyze' | 'validate', input: Input): Promise<Finding> {
  const response = await fetch('/api/repositories/' + action, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(live ? { 'X-TraceRoot-Session': sessionKey() } : {}) },
    body: JSON.stringify(input),
    signal: AbortSignal.timeout(180000),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Investigation unavailable.')
  return data as Finding
}

export function RepositoryLab() {
  const [mode, setMode] = useState<'sample' | 'github' | 'files'>('sample')
  const [url, setUrl] = useState('')
  const [revision, setRevision] = useState('')
  const [writer, setWriter] = useState('')
  const [schema, setSchema] = useState('')
  const [error, setError] = useState('SQLSTATE 42703: column "discount_code" of relation "orders" does not exist')
  const [type, setType] = useState('text')
  const [finding, setFinding] = useState<Finding | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  function reset() { setFinding(null); setMessage('') }
  async function run(validate: boolean) {
    setBusy(true); setMessage('')
    try {
      const result = await submit(validate ? 'validate' : 'analyze', {
        repository: mode === 'sample' ? 'bundled' : url.trim(),
        error, column_type: type,
        ...(mode === 'files' ? { revision: revision.trim().toLowerCase(), files: [writer.trim(), schema.trim()] } : {}),
        ...(validate && finding ? { revision: finding.revision } : {}),
      })
      setFinding(result)
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Investigation unavailable.')
    } finally { setBusy(false) }
  }
  return <section className="repo-lab">
    <div className="eyebrow">Repository investigation</div>
    <h1>Inspect a public codebase</h1>
    <p>Find a PostgreSQL missing-column mismatch in simple SQL files, then test a candidate in a disposable database table.</p>
    <div className="panel repo-form">
      <label>Source
        <select value={mode} disabled={busy} onChange={e => { setMode(e.target.value as 'sample' | 'github' | 'files'); reset() }}>
          <option value="sample">Bundled checkout example</option>
          <option value="github">Public GitHub repository</option>
          <option value="files">GitHub with pinned SQL file paths</option>
        </select>
      </label>
      {mode !== 'sample' && <label>GitHub repository URL
        <input type="url" placeholder="https://github.com/owner/repository" value={url} disabled={busy}
          onChange={e => { setUrl(e.target.value); reset() }} />
      </label>}
      {mode === 'files' && <>
        <label>Full commit SHA
          <input value={revision} maxLength={40} disabled={busy} placeholder="40 hexadecimal characters"
            onChange={e => { setRevision(e.target.value); reset() }} />
        </label>
        <label>INSERT SQL file path
          <input value={writer} disabled={busy} placeholder="sql/insert.sql"
            onChange={e => { setWriter(e.target.value); reset() }} />
        </label>
        <label>CREATE TABLE SQL file path
          <input value={schema} disabled={busy} placeholder="sql/schema.sql"
            onChange={e => { setSchema(e.target.value); reset() }} />
        </label>
      </>}
      <label>PostgreSQL error
        <textarea value={error} maxLength={1500} disabled={busy} onChange={e => { setError(e.target.value); reset() }} />
      </label>
      <label>Proposed column type
        <select value={type} disabled={busy} onChange={e => { setType(e.target.value); reset() }}>
          <option value="text">text</option><option value="integer">integer</option><option value="boolean">boolean</option>
        </select>
      </label>
      <button className="primary" disabled={busy || !error.trim() || (mode !== 'sample' && !url.trim()) || (mode === 'files' && (!/^[a-f0-9]{40}$/i.test(revision.trim()) || !writer.trim() || !schema.trim()))}
        onClick={() => { reset(); void run(false) }}>{busy ? 'Working…' : 'Investigate repository'}</button>
      <p className="note">Automatic lookup supports up to 12 SQL files. Use pinned file paths if GitHub limits lookup. Do not paste secrets. Source is read from GitHub and never executed. Error text is processed in memory.</p>
    </div>
    {message && <p role="alert">{message}</p>}
    {finding && <article className="panel repo-result" aria-live="polite">
      <div className="eyebrow">Investigation result</div>
      <h2>{finding.finding}</h2>
      <p className="note">Revision · <code>{finding.revision}</code></p>
      <p>Writer columns · {finding.insert_columns.join(', ')}</p>
      <p>Schema columns · {finding.schema_columns.join(', ')}</p>
      {([['Order writer', finding.writer], ['Table definition', finding.schema]] as const).map(([label, cite]) =>
        <section key={label}>
          <h3>{label}</h3>
          <p><code>{cite.path}:{cite.line}</code></p>
          <pre className="diff">{cite.excerpt}</pre>
          <details><summary>Source fingerprint</summary><code>{cite.sha256}</code></details>
        </section>)}
      {finding.validation ? <>
        <h3>Isolated validation passed</h3><p>{finding.validation}</p>
        <pre className="diff">{finding.patch}</pre>
        <p className="note">Candidate SQL only. The type is your selection. Constraints, existing data and deployment safety still need review. No repository or database was changed.</p>
      </> : <button className="primary" disabled={busy} onClick={() => void run(true)}>
        {busy ? 'Validating…' : 'Validate candidate in isolation'}
      </button>}
    </article>}
  </section>
}
