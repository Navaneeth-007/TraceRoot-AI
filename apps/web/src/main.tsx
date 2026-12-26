import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { LiveIntro } from './LiveIntro'
import { api, live, type Incident, type Summary, type Scenario } from './api'
import { Report } from './Report'
import { RepositoryLab } from './RepositoryLab'
import './style.css'

const paths = {
  branch: 'M6 3v12m0 0a3 3 0 1 0 0 6 3 3 0 1 0 0-6Zm0-3c7 0 12-1 12-6m0 0a2.5 2.5 0 1 1 0-5 2.5 2.5 0 1 1 0 5Z',
  run: 'M6 4 20 12 6 20Z',
  refresh: 'M20 5v6h-6m6 0a8 8 0 1 0-2 7',
  db: 'M4 6c0-5 16-5 16 0s-16 5-16 0Zm0 0v12c0 5 16 5 16 0V6M4 12c0 5 16 5 16 0',
  copy: 'M8 8h12v13H8zM4 16V3h11',
  clock: 'M12 7v5l3 2m6-2a9 9 0 1 0-18 0 9 9 0 1 0 18 0',
}
function Icon({ name }: { name: keyof typeof paths }) {
  return <svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" fill="none" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={paths[name]} /></svg>
}

function timestamp(iso: string) {
  return new Date(iso).toLocaleString('en-GB', {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit',
  })
}

const demos = {
  schema: ['Schema regression', 'Replay a synthetic checkout against an older PostgreSQL schema.', 'Order writer', 'discount_code', 'Table · orders', 'id, customer_id, created_at'],
  dependency: ['Dependency regression', 'Load a SKU validator written for Pydantic v1 using Pydantic v2.', 'SKU validator', 'Field(regex=…)', 'Pydantic v2', 'Field(pattern=…)'],
  configuration: ['Configuration regression', 'Check the timeout loaded by the checkout service against its operating limits.', 'Checkout settings', 'timeout_ms = 0', 'Allowed range', '1–5000 ms'],
}
function Preview({ scenario }: { scenario: Scenario }) {
  const [title, description, left, bad, right, good] = demos[scenario]
  return <div className="pane">
    <div className="eyebrow flex items-center gap-2"><Icon name="db" /> Fixture preview</div>
    <h2>{title}</h2><p>{description}</p>
    <div className="schema grid sm:grid-cols-2 gap-4">
      <div><h3>{left}</h3><code className="missing">{bad}</code></div>
      <div><h3>{right}</h3><code>{good}</code></div>
    </div>
    <p className="note">Run the demo to collect evidence. This preview is based on the fixture files.</p>
  </div>
}

function Investigation(props: Parameters<typeof Report>[0]) {
  const { item } = props
  const [clipboard, setClipboard] = useState<{record: Incident; label: string}>()
  const copy = clipboard?.record === item ? clipboard.label : 'Copy JSON'
  async function copyRecord() {
    try {
      await navigator.clipboard.writeText(JSON.stringify(item, null, 2))
      setClipboard({record: item, label: 'Copied'})
    } catch { setClipboard({record: item, label: 'Copy failed'}) }
  }
  return <article className="pane">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex items-center gap-3"><span className="tag">{item.status}</span><code>#{item.id.slice(0, 8)}</code></div>
      <button className="plain" onClick={copyRecord}><Icon name="copy" />{copy}</button>
    </div>
    <h2>{item.title}</h2>
    <p className="note">{item.service} · {timestamp(item.created_at)} local time</p>
    <div className="finding">
      <div className="eyebrow">Root cause</div>
      <p>{item.investigation.finding}</p>
    </div>
    <Report {...props} />
  </article>
}

function App() {
  const [repository, setRepository] = useState(false)
  const [scenario, setScenario] = useState<Scenario>('schema')
  const [history, setHistory] = useState<Summary[]>([])
  const [selected, setSelected] = useState<Incident | null>(null)
  const [busy, setBusy] = useState('Loading')
  const [error, setError] = useState('')

  async function act(label: string, action: () => Promise<void>) {
    setBusy(label)
    setError('')
    try { await action(); return true }
    catch (e) {
      setError(e instanceof Error && !(e instanceof TypeError) ? e.message : 'Cannot reach the API. Refresh and try again.')
      return false
    } finally { setBusy('') }
  }
  function refresh() {
    return act('Loading', async () => {
      const rows = await api.list()
      const current = rows.find(row => row.id === selected?.id) ?? rows[0]
      const detail = current ? await api.get(current.id) : null
      setHistory(rows)
      setSelected(detail)
    })
  }
  useEffect(() => { void refresh() }, [])

  function replay() {
    void act('Running', async () => {
      const item = await api.replay(scenario)
      setHistory(previous => [item, ...previous].slice(0, 50))
      setSelected(item)
    })
  }
  const welcome = live && !selected
  return <>
    <header>
      <div className="wrap flex items-center justify-between">
        <div className="brand"><span><Icon name="branch" /></span>TraceRoot <b>AI</b></div>
        <div className="environment">{live ? <><span className="online">Live demo</span>
          <button className="plain" onClick={() => setRepository(!repository)}>{repository ? 'Incident explorer' : 'Repository investigation'}</button>
          <a href="https://github.com/Navaneeth-007/TraceRoot-AI" target="_blank" rel="noopener noreferrer">GitHub ↗</a></> : 'Local workspace'}</div>
      </div>
    </header>
    <main className="wrap">
      {repository ? <RepositoryLab /> : <>
      {error && <div role="alert">{error} <button onClick={refresh} disabled={!!busy}>Retry</button></div>}
      {welcome ? <LiveIntro scenario={scenario} choose={setScenario} busy={busy} start={replay}/> : <>
      <div className="heading flex flex-wrap items-center justify-between gap-5">
        <div><div className="eyebrow">Investigations</div><h1>Incident explorer</h1></div>
        <div className="actions launch">
          <select aria-label="Demo scenario" value={scenario} disabled={!!busy} onChange={e => setScenario(e.target.value as Scenario)}>
            {Object.entries(demos).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
          </select>
        <button className="primary" disabled={!!busy} onClick={replay}><Icon name="run" />{busy === 'Running' ? 'Running…' : 'Run ' + scenario + ' demo'}</button></div>
      </div>

      <div className="layout grid items-start gap-5">
        <aside className="panel">
          <div className="rail flex items-center justify-between">
            <h3 className="flex gap-2 items-center"><Icon name="clock" /> Recent runs</h3>
            <button className="plain" aria-label="Refresh runs" disabled={!!busy} onClick={refresh}><Icon name="refresh" /></button>
          </div>
          <div className="runs">
            {!history.length && <div className="empty">{busy ? 'Loading…' : error ? 'History unavailable' : 'No runs yet'}</div>}
            {history.map(row => <button key={row.id} disabled={!!busy} aria-pressed={selected?.id === row.id}
              onClick={() => act('Loading', async () => setSelected(await api.get(row.id)))}>
              <span className="flex justify-between items-center gap-2"><code>#{row.id.slice(0, 8)}</code><small>{timestamp(row.created_at)}</small></span>
              <strong>{row.title}</strong>
            </button>)}
          </div>
        </aside>
        <section className="panel" aria-live="polite" aria-busy={!!busy}>
          {selected ? <Investigation key={selected.id} item={selected} busy={busy}
            change={(label, fn) => act(label, async () => setSelected(await fn()))} /> : <Preview scenario={scenario}/>}
        </section>
      </div>
      </>}
      {live && selected && <p className="note privacy">Temporary session · Runs expire after one hour or a server restart. Review decisions cannot publish changes.</p>}
      </>}
    </main>
  </>
}
createRoot(document.getElementById('root')!).render(<App />)
