export type ApiUser = { id: string; name: string; email: string }
export type Session = {
  session_id: string
  session_name?: string | null
  created_at?: string | number | null
  updated_at?: string | number | null
}
export type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  tools?: string[]
}
export type KnowledgeDocument = {
  id: string
  name?: string
  type?: string
  size?: string | number
  status?: string
  status_message?: string
  created_at?: string
}
export type Country = { code: string; name: string; region?: string }
export type GeoResponse<T> = { data: T; source?: string }

const API = import.meta.env.VITE_API_URL || '/api'

async function request<T>(path: string, token = '', init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${API}${path}`, { ...init, headers })
  if (!response.ok) {
    let detail = ''
    try {
      const body = await response.json()
      detail = body.detail || body.message || ''
    } catch {
      detail = await response.text().catch(() => '')
    }
    throw new Error(detail ? `${response.status}: ${detail}` : `${response.status}: ${response.statusText}`)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  register: (name: string, email: string, password: string) =>
    request<{ access_token: string; user: ApiUser }>('/auth/register', '', {
      method: 'POST', body: JSON.stringify({ name, email, password })
    }),
  login: (email: string, password: string) =>
    request<{ access_token: string; user: ApiUser }>('/auth/login', '', {
      method: 'POST', body: JSON.stringify({ email, password })
    }),
  config: (token: string) => request<AgentOsConfig>('/config', token),
  agents: (token: string) => request<AgentInfo[]>('/agents', token),
  sessions: (token: string, agentId: string, dbId: string) => {
    const query = new URLSearchParams({ type: 'agent', component_id: agentId, db_id: dbId, limit: '100' })
    return request<{ data: Session[] }>(`/sessions?${query}`, token)
  },
  runs: (token: string, sessionId: string, dbId: string) => {
    const query = new URLSearchParams({ type: 'agent', db_id: dbId })
    return request<unknown>(`/sessions/${encodeURIComponent(sessionId)}/runs?${query}`, token)
  },
  deleteSession: (token: string, sessionId: string, dbId: string) =>
    request<void>(`/sessions/${encodeURIComponent(sessionId)}?db_id=${encodeURIComponent(dbId)}`, token, { method: 'DELETE' }),
  renameSession: (token: string, sessionId: string, name: string) =>
    request<unknown>(`/sessions/${encodeURIComponent(sessionId)}/rename?type=agent`, token, {
      method: 'POST', body: JSON.stringify({ session_name: name })
    }),
  documents: (token: string, dbId: string) =>
    request<{ data?: KnowledgeDocument[] }>(`/knowledge/content?limit=100&db_id=${encodeURIComponent(dbId)}`, token),
  countries: () => request<GeoResponse<Country[]>>('/geo/countries'),
  regions: (countryCode: string) =>
    request<GeoResponse<string[]>>(`/geo/regions?pais=${encodeURIComponent(countryCode)}`),
  uploadDocument: (token: string, dbId: string, file: File, metadata: Record<string, string>) => {
    const form = new FormData()
    form.append('file', file)
    form.append('name', file.name)
    form.append('metadata', JSON.stringify(metadata))
    form.append('chunker', 'RecursiveChunker')
    form.append('chunk_size', '800')
    form.append('chunk_overlap', '120')
    return request<{ id: string; name?: string }>(`/knowledge/content?db_id=${encodeURIComponent(dbId)}`, token, { method: 'POST', body: form })
  },
  metrics: async (token: string) => {
    const today = new Date()
    const start = new Date(today)
    start.setDate(today.getDate() - 29)
    const params = new URLSearchParams({ starting_date: start.toISOString().slice(0, 10), ending_date: today.toISOString().slice(0, 10) })
    const [runs, tokens, models] = await Promise.all([
      request<{ metrics: Array<{ date: string; runs_count: number }>; total_runs: number; success_rate: number | null }>(`/os/metrics/runs?${params}`, token),
      request<{ metrics: Array<{ date: string; tokens_count: number }>; total_tokens: number }>(`/os/metrics/tokens?${params}`, token),
      request<{ models: Array<{ model_id: string; model_provider?: string; runs_count: number; runs_share: number }> }>(`/os/metrics/models?${params}`, token)
    ])
    return { runs, tokens, models }
  },
  run: async (
    token: string,
    agentId: string,
    message: string,
    sessionId: string | null,
    onEvent: (event: Record<string, unknown>) => void,
    signal?: AbortSignal
  ) => {
    const form = new FormData()
    form.append('message', message)
    form.append('stream', 'true')
    form.append('session_id', sessionId || '')
    const response = await fetch(`${API}/agents/${encodeURIComponent(agentId)}/runs`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: form,
      signal
    })
    if (!response.ok) {
      let message = `${response.status}: ${response.statusText}`
      try { message = (await response.json()).detail || message } catch { /* response has no JSON detail */ }
      throw new Error(message)
    }
    if (!response.body) throw new Error('El servidor no devolvió un flujo de respuesta')

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done })
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() || ''
      for (const frame of frames) {
        const payload = frame.split(/\r?\n/).filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trim()).join('\n')
        if (!payload || payload === '[DONE]') continue
        try { onEvent(JSON.parse(payload) as Record<string, unknown>) } catch { /* Ignore non-JSON keepalive frames. */ }
      }
      if (done) break
    }
  }
}

export type AgentInfo = { id: string; name?: string; model?: { id?: string } }
export type AgentOsConfig = {
  databases?: string[]
  session?: { dbs?: Array<{ db_id: string }> }
  agents?: Array<{ id: string; db_id?: string }>
}
