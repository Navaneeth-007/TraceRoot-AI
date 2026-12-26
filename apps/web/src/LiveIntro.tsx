import type { Scenario } from './api'

const examples = {
  schema: ['Database schema', 'orders.insert', 'A checkout fails after a database rollout.', 'PostgreSQL'],
  dependency: ['Dependency change', 'sku.validate', 'A library upgrade breaks SKU validation.', 'Pydantic'],
  configuration: ['Configuration drift', 'checkout.settings', 'A timeout setting prevents checkout from starting.', 'Settings'],
}

type IntroProps = {
  scenario: Scenario
  choose: (caseName: Scenario) => void
  busy: string
  start: () => void
}

export function LiveIntro({ scenario, choose, busy, start }: IntroProps) {
  const [title, operation, description, system] = examples[scenario]
  return <div className="welcome">
    <div className="intro">
      <div>
        <div className="eyebrow">Interactive incident lab</div>
        <h1>Find the cause.<br/>Test the repair.</h1>
        <p>Reproduce a checkout failure, follow the evidence and test a fix against the same request. You decide whether the patch passes review.</p>
        <button className="primary" onClick={start} disabled={!!busy}>
          {busy === 'Running' ? 'Replaying request…' : busy ? 'Connecting…' : 'Try live demo'} <span aria-hidden>→</span>
        </button>
        <p className="note">No sign-in or API key needed.</p>
      </div>
      <section className="console" aria-label="Scenario preview">
        <div className="console-top"><span>SCENARIO PREVIEW</span><span>orders-api</span></div>
        <div className="trace">
          <div><i/>POST {scenario === 'schema' ? '/orders' : '/checks/' + scenario} <b>500</b></div>
          <div><i/>{operation}</div>
          <div><i/>{system}</div>
        </div>
        <div className="console-bottom"><h2>{title}</h2><p>{description}</p></div>
      </section>
    </div>
    <h2 className="pick">Choose a failure to investigate</h2>
    <div className="options">
      {(Object.keys(examples) as Scenario[]).map((id,i) =>
        <button key={id} disabled={!!busy} onClick={() => choose(id)} aria-pressed={id === scenario}>
          <span>0{i+1}</span>{examples[id][0]}<i/>
        </button>)}
    </div>
    <p className="note">Synthetic data · Real validation checks · Runs expire after an hour or a server restart. Reviews stay in this session.</p>
  </div>
}
