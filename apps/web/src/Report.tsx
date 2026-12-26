import { useState } from 'react'
import { api, type Incident, type Proof, type Decision } from './api'

type Change = (label: string, fn: () => Promise<Incident>) => Promise<boolean>
type Props = { item: Incident; busy: string; change: Change }
const tabs = ['Evidence', 'Hypotheses', 'Repair', 'Activity'] as const

function Review({ item, proof, change, busy }: Props & { proof: Proof }) {
  const [confirm, setConfirm] = useState<Decision | null>(null)
  const state = item.events.at(-1)?.kind
  return <>
    <div className="checks">
      <div><b>× &nbsp; Before</b><p>{proof.before}</p></div>
      <div><b>✓ &nbsp; After</b><p>{proof.after}</p></div>
    </div>
    <p className="note">{proof.runner} · {proof.origin === 'supplied' ? 'Submitted proposal' : 'Local repair rule'}</p>
    <pre className="diff">{proof.diff.trimEnd().split('\n').map((line, i) =>
      <span key={i} className={line.startsWith('+') ? 'plus' : line.startsWith('-') ? 'minus' : ''}>{line || ' '}</span>)}</pre>
    <h3>Risk and rollback</h3><p>{proof.risk}</p>
    <details><summary>Source fingerprints</summary>
      {Object.entries(proof.sources).map(([file, hash]) => <p key={file}>{file}<br/><code>{hash}</code></p>)}
      <p>Patch<br/><code>{proof.digest}</code></p>
    </details>
    {state === 'verified' && !confirm && <div className="actions">
      <button className="primary" disabled={!!busy} onClick={() => setConfirm('approved')}>Approve for draft</button>
      <button className="plain danger" disabled={!!busy} onClick={() => setConfirm('rejected')}>Reject patch</button>
    </div>}
    {state === 'verified' && confirm && <div className="finding">
      <h3>{confirm === 'approved' ? 'Approve this patch locally?' : 'Reject this patch?'}</h3>
      <p>This review is final for this run. GitHub publishing requires a separate operator action.</p>
      <div className="actions">
        <button className="primary" disabled={!!busy}
          onClick={() => change('Reviewing', () => api.review(item.id, confirm, proof.digest))}>
          {confirm === 'approved' ? 'Confirm approval' : 'Confirm rejection'}
        </button>
        <button className="plain" onClick={() => setConfirm(null)}>Cancel</button>
      </div>
    </div>}
    {state === 'approved' && <div className="finding"><h3>Approved locally</h3>
      <p>Preview the draft against GitHub from the project root. This command is read-only.</p>
      <code>python -m scripts.remediate {item.id}</code></div>}
    {state === 'rejected' && <p className="notice">Patch rejected. Start another investigation to reconsider.</p>}
  </>
}

export function Report(props: Props) {
  const { item, busy, change } = props
  const [tab, setTab] = useState<typeof tabs[number]>('Evidence')
  const events = item.events
  const last = events.at(-1)
  const verified = events.find(e => e.kind === 'verified')
  const ready = !last || last.kind === 'diagnosed'
  async function validate() {
    if (await change('Validating', () => api.validate(item.id))) setTab('Repair')
  }
  return <>
    <div className="track" aria-label="Investigation progress">
      {['Replayed','Diagnosed','Verified','Reviewed'].map((label, i) =>
        <div key={label} className={i < 2 || (i === 2 && verified) || (i === 3 && ['approved','rejected'].includes(last?.kind || '')) ? 'complete' : ''}>{label}</div>)}
    </div>
    <nav aria-label="Incident details">{tabs.map(name =>
      <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}>{name}</button>)}</nav>
    {tab === 'Evidence' && <dl>{item.investigation.evidence.map(({source, value}, i) =>
      <div key={source} className="evidence"><dt><span>E{i+1}</span> {source}</dt><dd><code>{value}</code></dd></div>
    )}</dl>}
    {tab === 'Hypotheses' && <div className="hypotheses">
      <p className="note">Ranked by matching observations. The HTTP failure alone cannot identify a cause.</p>
      {item.hypotheses.map(h => <div key={h.case}>
        <div className="flex justify-between gap-2"><h3>{h.cause}</h3><b>{h.refs.length}/4</b></div>
        <meter min={0} max={4} value={h.refs.length} aria-label={h.cause}/>
        <p className="note">Matches {h.refs.map(r => 'E'+r).join(', ')}{h.missing.length ? ' · Missing ' + h.missing.join(', ') : ' · All expected signals present'}</p>
      </div>)}
    </div>}
    {tab === 'Activity' && <div className="journal">
      {!events.length && <p>Imported from the original incident store.</p>}
      {events.map(e => <details key={e.sequence}>
        <summary>{e.sequence} · {e.kind} {e.kind === 'diagnosed' && '('+e.payload.source+')'} <small>{new Date(e.at).toLocaleString()}</small></summary>
        <p>Event checksum</p><code>{e.checksum}</code>
      </details>)}
      <p className="note">The API checks the event chain each time this incident loads.</p>
    </div>}
    {tab === 'Repair' && ready && <>
      <p>Reproduce this failure in a disposable control, then test the proposed change against the same contract.</p>
      <details><summary>Use Codex CLI instead</summary>
        <p>With a signed-in CLI, run this from the project root and refresh. Only a matching proposal with evidence can pass.</p>
        <code>python -m scripts.remediate {item.id} --codex</code>
      </details>
    </>}
    {tab === 'Repair' && verified && <Review {...props} proof={verified.payload}/>}
    {last?.kind === 'blocked' && <p className="notice">{last.payload.reason}</p>}
    <div className="footer">
      <span className="note">Target unchanged · No automatic merge</span>
      {ready ? <button className="primary" onClick={validate} disabled={!!busy}>
        {busy === 'Validating' ? 'Validating…' : 'Validate repair'}
      </button> : tab !== 'Repair' && <button className="plain" onClick={() => setTab('Repair')}>{last.kind} · View repair →</button>}
    </div>
  </>
}
