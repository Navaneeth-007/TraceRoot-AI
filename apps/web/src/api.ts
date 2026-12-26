export type Scenario = 'schema' | 'dependency' | 'configuration'
export type Decision = 'approved' | 'rejected'
export interface Summary {
  id: string
  title: string
  service: string
  status: string
  created_at: string
}
export interface Proof {
  path: string
  diff: string
  digest: string
  before: string
  after: string
  risk: string
  runner: string
  origin: 'local' | 'supplied'
  sources: Record<string,string>
}
type Entry = {
  at: string
  checksum: string
  sequence: number
} & (
  | { kind: 'verified'; payload: Proof }
  | { kind: 'diagnosed'; payload: { source: string; case: Scenario } }
  | { kind: 'blocked'; payload: { reason: string } }
  | { kind: Decision; payload: { digest: string } }
)
export interface Incident extends Summary {
  investigation: {
    finding: string
    evidence: { source: string; value: string }[]
  }
  hypotheses: { case: Scenario; cause: string; refs: number[]; missing: string[] }[]
  events: Entry[]
}

export const live = import.meta.env.MODE === 'demo'

export function sessionKey() {
  const existing = sessionStorage.getItem('traceroot.session')
  if (existing) return existing
  const bytes = crypto.getRandomValues(new Uint8Array(32))
  const key = Array.from(bytes, n => n.toString(16).padStart(2, '0')).join('')
  sessionStorage.setItem('traceroot.session', key)
  return key
}

async function request<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const response = await fetch('/api/' + path, {
    method, signal: AbortSignal.timeout(live ? 90000 : 12000),
    headers: {
      ...(live ? {'X-TraceRoot-Session': sessionKey()} : {}),
      ...(data ? {'Content-Type': 'application/json'} : {}),
    },
    ...(data ? { body: JSON.stringify(data) } : {}),
  })
  if (!response.ok) {
    const message = await response.json().catch(() => null)
    throw new Error(message?.detail || 'Service unavailable. Refresh and try again.')
  }
  return response.json()
}

export const api = {
  list: () => request<Summary[]>('incidents'),
  get: (id: string) => request<Incident>('incidents/' + id),
  replay: (scenario: Scenario) => request<Incident>(scenario === 'schema' ? 'demo' : 'demo?case=' + scenario, 'POST'),
  validate: (id: string) => request<Incident>('incidents/' + id + '/validate', 'POST'),
  review: (id: string, action: Decision, digest: string) =>
    request<Incident>('incidents/' + id + '/review', 'POST', { action, digest }),
}
