export interface Summary {
  id: string
  title: string
  service: string
  status: string
  created_at: string
}
export interface Incident extends Summary {
  investigation: {
    finding: string
    evidence: { source: string; value: string }[]
  }
}

async function request<T>(path: string, method = 'GET'): Promise<T> {
  const response = await fetch('/api/' + path, { method, signal: AbortSignal.timeout(12000) })
  if (!response.ok) {
    const message = await response.json().catch(() => null)
    throw new Error(message?.detail || 'Service unavailable. Check the local stack.')
  }
  return response.json()
}

export const api = {
  list: () => request<Summary[]>('incidents'),
  get: (id: string) => request<Incident>('incidents/' + id),
  replay: () => request<Incident>('demo', 'POST'),
}
