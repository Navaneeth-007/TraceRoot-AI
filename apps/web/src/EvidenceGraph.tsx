import { useState } from 'react'
import type { Incident } from './api'

/** Each edge comes directly from the citations returned by the investigator. */
export function EvidenceGraph({ item }: { item: Incident }) {
  const [selected, select] = useState(0)
  const { hypotheses, investigation: { evidence } } = item
  const active = hypotheses[selected]
  return <div className="graph">
    <h3>Evidence graph</h3>
    <p className="note">Choose a hypothesis to trace its supporting observations. A shared HTTP failure alone cannot identify a cause.</p>
    <div className="network">
      <div className="facts">{evidence.map(({ source }, i) =>
        <div key={source} className={active.refs.includes(i+1) ? 'linked' : ''}>
          <b>E{i+1}</b> {source}
        </div>)}</div>
      <svg role="img" aria-label="Links between evidence and hypotheses" viewBox="0 0 100 100" preserveAspectRatio="none">
        {hypotheses.map((h,i) => h.refs.map(ref => {
          const a = (ref - .5)*100/evidence.length
          const b = (i + .5)*100/hypotheses.length
          return <path key={h.case+ref} d={`M0 ${a} C45 ${a} 55 ${b} 100 ${b}`}
            stroke={selected === i ? '#00896f' : '#bdcdd1'}
            fill="none" strokeWidth={selected === i ? 2 : 1} vectorEffect="non-scaling-stroke"/>
        }))}
      </svg>
      <div className="causes">{hypotheses.map((h,i) =>
        <button key={h.case} aria-pressed={selected === i} onClick={() => select(i)}>
          <span>{h.cause}</span><b>{h.refs.length}/{evidence.length}</b>
        </button>)}</div>
    </div>
    <p className="note">{active.missing.length ? 'Missing evidence · ' + active.missing.join(', ') : 'All expected signals present'}</p>
    <dl>{active.refs.map(r =>
      <div key={r} className="evidence"><dt><span>E{r}</span> {evidence[r-1].source}</dt>
        <dd><code>{evidence[r-1].value}</code></dd></div>)}</dl>
  </div>
}
