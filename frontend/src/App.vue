<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  Activity, BookOpen, ChevronDown, CloudSun, FileUp, Leaf, LoaderCircle, LogOut,
  MapPin, MessageCircle, Pencil, Plus, RefreshCw, Send, Sparkles, Trash2, X
} from 'lucide-vue-next'
import { api, type AgentInfo, type ApiUser, type ChatMessage, type Country, type KnowledgeDocument, type Session } from './api'

type View = 'chat' | 'activity'
type AuthMode = 'login' | 'register'
type Metrics = Awaited<ReturnType<typeof api.metrics>>

const token = ref(sessionStorage.getItem('agroguide-token') || '')
const user = ref<ApiUser | null>(readUser())
const authMode = ref<AuthMode>('register')
const authName = ref('')
const authEmail = ref('')
const authPassword = ref('')
const authBusy = ref(false)
const authError = ref('')
const view = ref<View>('chat')
const sessions = ref<Session[]>([])
const currentSessionId = ref<string | null>(null)
const messages = ref<ChatMessage[]>([])
const agents = ref<AgentInfo[]>([])
const agentId = ref('agroguide')
const dbId = ref('')
const isSending = ref(false)
const input = ref('')
const pageError = ref('')
const knowledgeError = ref('')
const isKnowledgeOpen = ref(false)
const documents = ref<KnowledgeDocument[]>([])
const isUploading = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)
const messagesElement = ref<HTMLElement | null>(null)
const accountMenuOpen = ref(false)
const metrics = ref<Metrics | null>(null)
const metricsLoading = ref(false)
const metricsError = ref('')
const countries = ref<Country[]>([])
const selectedCountry = ref('')
const regions = ref<string[]>([])
const selectedRegion = ref('')
const selectedCultivo = ref('')
const geoError = ref('')
const lastReplyTools = computed(() => messages.value.filter((message) => message.role === 'assistant').flatMap((message) => message.tools ?? []))
const initials = computed(() => user.value?.name?.trim().slice(0, 1).toUpperCase() || 'A')
const selectedCountryName = computed(() => countries.value.find((country) => country.code === selectedCountry.value)?.name ?? '')
const totalDocuments = computed(() => documents.value.length)
const runBars = computed(() => (metrics.value?.runs.metrics ?? []).slice(-14).map((item) => item.runs_count))
const tokenBars = computed(() => (metrics.value?.tokens.metrics ?? []).slice(-14).map((item) => item.tokens_count))
const topModel = computed(() => metrics.value?.models.models?.[0])

function readUser(): ApiUser | null {
  try { return JSON.parse(sessionStorage.getItem('agroguide-user') || 'null') as ApiUser | null } catch { return null }
}

function persistAuth(accessToken: string, account: ApiUser) {
  token.value = accessToken
  user.value = account
  sessionStorage.setItem('agroguide-token', accessToken)
  sessionStorage.setItem('agroguide-user', JSON.stringify(account))
}

async function submitAuth() {
  authBusy.value = true
  authError.value = ''
  try {
    const result = authMode.value === 'register'
      ? await api.register(authName.value.trim(), authEmail.value.trim(), authPassword.value)
      : await api.login(authEmail.value.trim(), authPassword.value)
    persistAuth(result.access_token, result.user)
    await loadWorkspace()
  } catch (error) {
    authError.value = error instanceof Error ? error.message : 'No se pudo iniciar sesión.'
  } finally {
    authBusy.value = false
  }
}

function signOut() {
  token.value = ''
  user.value = null
  sessions.value = []
  currentSessionId.value = null
  messages.value = []
  sessionStorage.removeItem('agroguide-token')
  sessionStorage.removeItem('agroguide-user')
  accountMenuOpen.value = false
}

async function loadCountries() {
  geoError.value = ''
  try {
    const response = await api.countries()
    countries.value = response.data ?? []
    if (!selectedCountry.value) {
      selectedCountry.value = countries.value.some((country) => country.code === 'EC')
        ? 'EC'
        : countries.value[0]?.code ?? ''
    }
    await loadRegions()
  } catch (error) {
    geoError.value = error instanceof Error ? error.message : 'No se pudo cargar el catálogo de países.'
  }
}

async function loadRegions() {
  selectedRegion.value = ''
  regions.value = []
  if (!selectedCountry.value) return
  try {
    const response = await api.regions(selectedCountry.value)
    regions.value = response.data ?? []
  } catch (error) {
    geoError.value = error instanceof Error ? error.message : 'No se pudieron cargar las regiones.'
  }
}

function geographicContext() {
  const parts: string[] = []
  if (selectedCountryName.value) parts.push(`Pais: ${selectedCountryName.value}`)
  if (selectedRegion.value) parts.push(`Region: ${selectedRegion.value}`)
  return parts.length ? `[Contexto geografico: ${parts.join(' | ')}]` : ''
}

function cleanQuestion(value: string) {
  return value.replace(/^\[Contexto geografico:[^\]]*\]\s*/i, '').trim()
}

async function loadWorkspace() {
  pageError.value = ''
  try {
    const [config, foundAgents] = await Promise.all([api.config(token.value), api.agents(token.value)])
    agents.value = foundAgents
    const configuredAgent = config.agents?.find((agent) => agent.id === 'agroguide') ?? config.agents?.[0]
    agentId.value = configuredAgent?.id ?? foundAgents.find((agent) => agent.id === 'agroguide')?.id ?? foundAgents[0]?.id ?? 'agroguide'
    dbId.value = configuredAgent?.db_id ?? config.session?.dbs?.[0]?.db_id ?? config.databases?.[0] ?? ''
    await Promise.all([loadCountries(), loadSessions(), loadDocuments()])
  } catch (error) {
    pageError.value = error instanceof Error ? error.message : 'No se pudo conectar con AgentOS.'
  }
}

async function loadSessions() {
  if (!token.value || !dbId.value) return
  const response = await api.sessions(token.value, agentId.value, dbId.value)
  sessions.value = response.data ?? []
}

async function loadDocuments() {
  if (!token.value || !dbId.value) return
  knowledgeError.value = ''
  try {
    const response = await api.documents(token.value, dbId.value)
    documents.value = response.data ?? []
  } catch (error) {
    knowledgeError.value = error instanceof Error ? error.message : 'No se pudo consultar la base vectorial.'
    documents.value = []
  }
}

async function openSession(session: Session) {
  if (!dbId.value) return
  pageError.value = ''
  currentSessionId.value = session.session_id
  messages.value = []
  view.value = 'chat'
  try {
    const response = await api.runs(token.value, session.session_id, dbId.value)
    const record = response as { data?: unknown[]; runs?: unknown[]; session?: { runs?: unknown[] } }
    const runs = Array.isArray(response) ? response : record.data ?? record.runs ?? record.session?.runs ?? []
    const history: ChatMessage[] = []
    for (const item of runs) {
      const run = item as { run_input?: unknown; input?: unknown; content?: unknown; run_response?: unknown; tools?: Array<{ tool_name?: string; name?: string }> }
      const rawInput = run.run_input ?? run.input
      const question = typeof rawInput === 'string' ? rawInput : typeof rawInput === 'object' && rawInput !== null ? String((rawInput as Record<string, unknown>).input_content ?? '') : ''
      const answer = typeof run.content === 'string' ? run.content : typeof run.run_response === 'string' ? run.run_response : ''
      const clean = cleanQuestion(question)
      if (clean) history.push({ id: crypto.randomUUID(), role: 'user', content: clean })
      if (answer) history.push({ id: crypto.randomUUID(), role: 'assistant', content: answer, tools: run.tools?.map((tool) => tool.tool_name ?? tool.name ?? 'Herramienta') })
    }
    messages.value = history
    await scrollToBottom()
  } catch (error) {
    pageError.value = error instanceof Error ? error.message : 'No se pudo abrir la conversación.'
  }
}

function newConversation() {
  currentSessionId.value = null
  messages.value = []
  view.value = 'chat'
  pageError.value = ''
}

async function renameSession(session: Session) {
  const currentName = session.session_name || 'Conversación sin título'
  const nextName = window.prompt('Nombre de la conversación', currentName)?.trim()
  if (!nextName || nextName === currentName) return
  try {
    await api.renameSession(token.value, session.session_id, nextName)
    session.session_name = nextName
  } catch (error) {
    pageError.value = error instanceof Error ? error.message : 'No se pudo renombrar la sesión.'
  }
}

async function deleteSession(session: Session) {
  const name = session.session_name || 'esta conversación'
  if (!window.confirm(`¿Eliminar “${name}”? Esta acción no se puede deshacer.`)) return
  try {
    await api.deleteSession(token.value, session.session_id, dbId.value)
    sessions.value = sessions.value.filter((item) => item.session_id !== session.session_id)
    if (currentSessionId.value === session.session_id) newConversation()
  } catch (error) {
    pageError.value = error instanceof Error ? error.message : 'No se pudo eliminar la sesión.'
  }
}

async function sendMessage() {
  const question = input.value.trim()
  if (!question || isSending.value || !agentId.value) return
  input.value = ''
  pageError.value = ''
  isSending.value = true
  const sessionIdBefore = currentSessionId.value
  messages.value.push({ id: crypto.randomUUID(), role: 'user', content: question })
  const answer: ChatMessage = { id: crypto.randomUUID(), role: 'assistant', content: '', tools: [] }
  messages.value.push(answer)
  await scrollToBottom()
  let completeText = ''
  const context = geographicContext()
  const payload = context ? `${context}\n\n${question}` : question
  try {
    await api.run(token.value, agentId.value, payload, currentSessionId.value, (event) => {
      const kind = String(event.event ?? event.type ?? '')
      if (typeof event.session_id === 'string') {
        currentSessionId.value = event.session_id
        if (!sessions.value.some((item) => item.session_id === event.session_id)) {
          sessions.value.unshift({ session_id: event.session_id, session_name: question.slice(0, 55), created_at: new Date().toISOString() })
        }
      }
      if (kind.toLowerCase().includes('tool') && (event.tool_name || event.name)) {
        const tool = String(event.tool_name ?? event.name)
        if (!answer.tools?.includes(tool)) answer.tools?.push(tool)
      }
      if (typeof event.content === 'string' && (kind.toLowerCase().includes('content') || !kind)) {
        const chunk = event.content
        completeText = chunk.startsWith(completeText) ? chunk : `${completeText}${chunk}`
        answer.content = completeText
      }
      if (event.error) pageError.value = String(event.error)
      void scrollToBottom()
    })
    if (!sessionIdBefore && currentSessionId.value) {
      try {
        await api.renameSession(token.value, currentSessionId.value, question.slice(0, 55))
      } catch {
        // Si el renombrado falla, AgentOS conserva el nombre generado.
      }
    }
    await loadSessions()
    await scrollToBottom()
  } catch (error) {
    answer.content = answer.content || 'No pude completar la respuesta.'
    pageError.value = error instanceof Error ? error.message : 'Error al ejecutar el agente.'
  } finally {
    isSending.value = false
  }
}

async function waitForProcessing(maxMs = 90000) {
  const deadline = Date.now() + maxMs
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 3000))
    await loadDocuments()
    const pending = documents.value.some((document) => ['processing', 'pending'].includes((document.status || '').toLowerCase()))
    if (!pending) return
  }
}

async function uploadSelectedFile(event: Event) {
  const inputElement = event.target as HTMLInputElement
  const file = inputElement.files?.[0]
  if (!file || !dbId.value) return
  if (!selectedCountryName.value) {
    knowledgeError.value = 'Selecciona un país antes de cargar el documento.'
    inputElement.value = ''
    return
  }
  isUploading.value = true
  knowledgeError.value = ''
  try {
    await api.uploadDocument(token.value, dbId.value, file, {
      pais: selectedCountryName.value,
      region: selectedRegion.value || 'Todo el país',
      cultivo: selectedCultivo.value.trim() || 'general',
      idioma: 'es',
      categoria: 'documento agrícola'
    })
    await loadDocuments()
    isKnowledgeOpen.value = true
    void waitForProcessing()
  } catch (error) {
    knowledgeError.value = error instanceof Error ? error.message : 'No se pudo cargar el documento.'
  } finally {
    isUploading.value = false
    inputElement.value = ''
  }
}

async function loadActivity() {
  metricsLoading.value = true
  metricsError.value = ''
  try {
    metrics.value = await api.metrics(token.value)
  } catch (error) {
    metricsError.value = error instanceof Error ? error.message : 'No se pudieron cargar las métricas.'
  } finally {
    metricsLoading.value = false
  }
}

function barHeight(value: number, values: number[]) {
  const largest = Math.max(...values, 1)
  return `${Math.max(value ? 5 : 2, (value / largest) * 100)}%`
}

function formatDate(value?: string | number | null) {
  if (value === null || value === undefined || value === '') return '—'
  const number = typeof value === 'number' || /^\d+(\.\d+)?$/.test(String(value)) ? Number(value) : null
  const date = number === null ? new Date(value) : new Date(number > 1e12 ? number : number * 1000)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString('es-EC')
}

function formatMessage(value: string) {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/^#{1,6}\s+(.+)$/gm, '<strong>$1</strong>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/^\s*[-*]\s+(.+)$/gm, '<span class="md-bullet">•</span> $1')
    .replace(/\n/g, '<br>')
}

async function scrollToBottom() {
  await nextTick()
  if (messagesElement.value) messagesElement.value.scrollTop = messagesElement.value.scrollHeight
}

watch(view, async (next) => { if (next === 'activity') await loadActivity() })
watch(messages, () => { void scrollToBottom() }, { deep: true })
onMounted(() => { if (token.value) void loadWorkspace() })
</script>

<template>
  <div v-if="!token" class="auth-screen">
    <section class="auth-card">
      <div class="auth-story">
        <div class="brand-lockup"><div class="brand-mark"><Leaf :size="20" /></div><div><b>AgroGuide AI</b><small>Tu asistente agrícola</small></div></div>
        <span class="eyebrow-pill"><Sparkles :size="14" /> Inteligencia artificial para el agro</span>
        <h1>El campo,<br /><span>más claro.</span></h1>
        <p>Consulta cultivos, plagas, riego y clima con documentos de tu región y datos meteorológicos reales.</p>
        <div class="auth-benefits">
          <div><CloudSun :size="18" /><span><b>Clima en tiempo real</b><small>Open-Meteo por coordenadas</small></span></div>
          <div><BookOpen :size="18" /><span><b>Conocimiento por región</b><small>Documentos filtrados por país y región</small></span></div>
          <div><MessageCircle :size="18" /><span><b>Conversaciones organizadas</b><small>Sesiones persistentes con AgentOS</small></span></div>
        </div>
      </div>
      <div class="auth-form-wrap">
        <span class="kicker">BIENVENIDO A AGROGUIDE</span>
        <h2>{{ authMode === 'register' ? 'Crea tu cuenta' : 'Inicia sesión' }}</h2>
        <p class="auth-subtitle">{{ authMode === 'register' ? 'Regístrate para comenzar a consultar.' : 'Continúa tus conversaciones con AgroGuide.' }}</p>
        <form class="auth-form" @submit.prevent="submitAuth">
          <label v-if="authMode === 'register'">Nombre<input v-model="authName" required minlength="2" autocomplete="name" placeholder="Tu nombre" /></label>
          <label>Correo electrónico<input v-model="authEmail" required type="email" autocomplete="email" placeholder="tu@correo.com" /></label>
          <label>Contraseña<input v-model="authPassword" required type="password" minlength="8" autocomplete="current-password" placeholder="Mínimo 8 caracteres" /></label>
          <p v-if="authError" class="inline-error">{{ authError }}</p>
          <button class="button button-dark button-wide" type="submit" :disabled="authBusy">
            <LoaderCircle v-if="authBusy" :size="17" class="spin" />
            {{ authBusy ? 'Conectando…' : authMode === 'register' ? 'Crear cuenta' : 'Iniciar sesión' }}
          </button>
        </form>
        <p class="auth-switch">{{ authMode === 'register' ? '¿Ya tienes cuenta?' : '¿Aún no tienes cuenta?' }}
          <button type="button" @click="authMode = authMode === 'register' ? 'login' : 'register'; authError = ''">{{ authMode === 'register' ? 'Inicia sesión' : 'Regístrate' }}</button>
        </p>
        <p class="api-hint">Conectado al backend AgentOS local</p>
      </div>
    </section>
  </div>

  <div v-else class="workspace">
    <aside class="sidebar">
      <div class="brand-lockup sidebar-brand"><div class="brand-mark"><Leaf :size="18" /></div><div><b>AgroGuide AI</b><small>Tu asistente agrícola</small></div></div>
      <button class="account-summary" type="button" @click="accountMenuOpen = !accountMenuOpen">
        <span class="avatar">{{ initials }}</span><span class="account-copy"><b>{{ user?.name }}</b><small>{{ user?.email }}</small></span><ChevronDown :size="16" />
      </button>
      <div v-if="accountMenuOpen" class="account-popover">
        <div><b>{{ user?.name }}</b><small>{{ user?.email }}</small></div>
        <button type="button" class="signout-button" @click="signOut"><LogOut :size="15" /> Cerrar sesión</button>
      </div>
      <nav class="workspace-nav" aria-label="Secciones">
        <button :class="{ active: view === 'chat' }" type="button" @click="view = 'chat'"><MessageCircle :size="16" /> Chat</button>
        <button :class="{ active: view === 'activity' }" type="button" @click="view = 'activity'"><Activity :size="16" /> Actividad</button>
      </nav>
      <button type="button" class="button button-dark new-chat" @click="newConversation"><Plus :size="18" /> Nueva conversación</button>

      <section class="knowledge-card">
        <button class="knowledge-toggle" type="button" :aria-expanded="isKnowledgeOpen" @click="isKnowledgeOpen = !isKnowledgeOpen; void loadDocuments()">
          <BookOpen :size="17" class="green-icon" />
          <span class="knowledge-heading"><b>Base de conocimiento</b><small>{{ totalDocuments }} documento{{ totalDocuments === 1 ? '' : 's' }} · PDF, DOCX, TXT…</small></span>
          <ChevronDown :size="17" class="chevron" :class="{ rotated: isKnowledgeOpen }" />
        </button>
        <div v-if="isKnowledgeOpen" class="knowledge-content">
          <p class="upload-context"><MapPin :size="12" /> {{ selectedCountryName || 'Sin país' }} · {{ selectedRegion || 'Todo el país' }}</p>
          <label class="upload-field">Cultivo (opcional)<input v-model="selectedCultivo" maxlength="60" placeholder="Ej. maíz, café, cacao" /></label>
          <input ref="uploadInput" type="file" accept=".pdf,.docx,.txt,.md,.csv" class="hidden-input" @change="uploadSelectedFile" />
          <button type="button" class="button button-outline upload-button" :disabled="isUploading || !dbId || !selectedCountryName" @click="uploadInput?.click()">
            <LoaderCircle v-if="isUploading" :size="16" class="spin" /><FileUp v-else :size="16" />
            {{ isUploading ? 'Procesando…' : 'Cargar documento' }}
          </button>
          <p v-if="!selectedCountryName" class="knowledge-hint">Elige un país en el contexto del chat para etiquetar el documento.</p>
          <p v-if="knowledgeError" class="knowledge-error">{{ knowledgeError }}</p>
          <div v-else-if="documents.length" class="document-list">
            <div v-for="document in documents" :key="document.id" class="document-row">
              <span class="document-name" :title="document.name">{{ document.name || 'Archivo sin nombre' }}</span>
              <span class="document-status" :class="`status-${(document.status || 'pending').toLowerCase()}`">{{ document.status || 'pendiente' }}</span>
            </div>
          </div>
          <p v-else class="no-documents">Aún no hay archivos cargados.</p>
        </div>
      </section>

      <div class="sessions-block">
        <div class="sessions-heading"><span>CONVERSACIONES</span><button type="button" aria-label="Actualizar conversaciones" title="Actualizar" @click="loadSessions"><RefreshCw :size="14" /></button></div>
        <div v-if="sessions.length" class="sessions-list">
          <div v-for="session in sessions" :key="session.session_id" class="session-row" :class="{ selected: currentSessionId === session.session_id }">
            <button class="session-open" type="button" @click="openSession(session)">
              <span>{{ session.session_name || 'Conversación sin título' }}</span><small>{{ formatDate(session.updated_at || session.created_at) }}</small>
            </button>
            <div class="session-actions">
              <button type="button" title="Renombrar" aria-label="Renombrar conversación" @click="renameSession(session)"><Pencil :size="13" /></button>
              <button type="button" title="Eliminar" aria-label="Eliminar conversación" @click="deleteSession(session)"><Trash2 :size="13" /></button>
            </div>
          </div>
        </div>
        <div v-else class="empty-sessions"><MessageCircle :size="20" /><b>Sin conversaciones</b><span>Envía una pregunta para crear la primera.</span></div>
      </div>
      <div class="sidebar-footer"><span class="connection-dot"></span><span>AgentOS</span><code>{{ agentId }}</code></div>
    </aside>

    <main class="main-panel">
      <header class="topbar">
        <div><span class="kicker">{{ view === 'chat' ? 'ESPACIO DE TRABAJO' : 'PANEL DE ANÁLISIS' }}</span><b>{{ view === 'chat' ? 'Asistente AgroGuide' : 'Actividad y consumo' }}</b></div>
        <div class="topbar-actions">
          <span v-if="selectedCountryName" class="agent-badge"><MapPin :size="14" /> {{ selectedCountryName }}{{ selectedRegion ? ` · ${selectedRegion}` : '' }}</span>
          <span class="agent-badge"><Sparkles :size="14" /> Agno AgentOS</span>
          <button type="button" class="top-account" @click="accountMenuOpen = !accountMenuOpen"><span class="avatar">{{ initials }}</span><span><b>{{ user?.name }}</b><small>Cuenta y ajustes</small></span><ChevronDown :size="14" /></button>
        </div>
      </header>

      <section v-if="view === 'chat'" class="chat-workspace">
        <div ref="messagesElement" class="chat-scroll">
          <div v-if="pageError" class="error-banner"><span>{{ pageError }}</span><button type="button" aria-label="Cerrar aviso" @click="pageError = ''"><X :size="15" /></button></div>
          <div v-if="messages.length === 0" class="welcome-state">
            <span class="eyebrow-pill"><Sparkles :size="14" /> Inteligencia artificial para el agro</span>
            <h1>El campo,<br /><span>más claro.</span></h1>
            <p>Pregunta sobre cultivos, plagas, fertilización, riego o clima. AgroGuide combina tus documentos con datos reales de Open-Meteo y búsqueda web.</p>
            <div class="welcome-cards">
              <article><span class="number">1</span><CloudSun :size="18" /><b>Clima y ubicación</b><p>Consulta el clima actual y las coordenadas de cualquier región.</p></article>
              <article><span class="number">2</span><BookOpen :size="18" /><b>Conocimiento por región</b><p>Sube documentos agrícolas y recupéralos filtrados por país y región.</p></article>
              <article><span class="number">3</span><MessageCircle :size="18" /><b>Conversaciones organizadas</b><p>Retoma tus sesiones desde el historial.</p></article>
            </div>
            <small>Elige un país y una región en la barra inferior para dar contexto a tus preguntas.</small>
          </div>
          <div v-else class="message-list">
            <article v-for="message in messages" :key="message.id" class="message" :class="message.role">
              <span class="message-avatar">{{ message.role === 'user' ? initials : 'A' }}</span>
              <div class="message-body">
                <span class="message-author">{{ message.role === 'user' ? user?.name : 'AgroGuide' }}</span>
                <p class="message-text" v-html="formatMessage(message.content || (isSending && message.role === 'assistant' ? 'AgroGuide está consultando…' : ''))"></p>
                <div v-if="message.tools?.length" class="tool-pills"><span v-for="tool in message.tools" :key="tool"><Sparkles :size="12" /> {{ tool }}</span></div>
              </div>
            </article>
            <div v-if="isSending" class="typing-indicator"><span></span><span></span><span></span></div>
          </div>
        </div>
        <form class="composer" @submit.prevent="sendMessage">
          <div class="geo-bar">
            <span class="geo-label"><MapPin :size="13" /> Contexto</span>
            <select v-model="selectedCountry" aria-label="País" @change="loadRegions">
              <option v-if="!countries.length" value="">Cargando países…</option>
              <option v-for="country in countries" :key="country.code" :value="country.code">{{ country.name }}</option>
            </select>
            <select v-model="selectedRegion" aria-label="Región" :disabled="!regions.length">
              <option value="">Todo el país</option>
              <option v-for="region in regions" :key="region" :value="region">{{ region }}</option>
            </select>
            <span v-if="geoError" class="geo-error" :title="geoError">sin geografía</span>
          </div>
          <div class="composer-field"><textarea v-model="input" rows="1" maxlength="4000" placeholder="Pregunta sobre cultivos, plagas, riego o clima…" :disabled="isSending" @keydown.enter.exact.prevent="sendMessage"></textarea><span class="composer-dot"></span></div>
          <button type="submit" class="send-button" aria-label="Enviar mensaje" :disabled="!input.trim() || isSending"><LoaderCircle v-if="isSending" :size="18" class="spin" /><Send v-else :size="18" /></button>
          <small>Las recomendaciones agrícolas deben validarse con un técnico local.</small>
        </form>
      </section>

      <section v-else class="activity-workspace">
        <div class="activity-toolbar"><p>Métricas de AgentOS de los últimos 30 días</p><button type="button" class="button button-outline" :disabled="metricsLoading" @click="loadActivity"><RefreshCw :size="15" :class="{ spin: metricsLoading }" /> Actualizar</button></div>
        <p v-if="metricsError" class="error-banner">{{ metricsError }}</p>
        <div class="stat-grid">
          <article class="stat-card"><span>Tareas ejecutadas</span><b>{{ metricsLoading ? '…' : metrics?.runs.total_runs ?? '—' }}</b><small>Últimos 30 días</small><Activity :size="17" /></article>
          <article class="stat-card"><span>Tokens utilizados</span><b>{{ metricsLoading ? '…' : metrics?.tokens.total_tokens.toLocaleString() ?? '—' }}</b><small>Consumo reportado por AgentOS</small><Sparkles :size="17" /></article>
          <article class="stat-card"><span>Modelos utilizados</span><b>{{ metricsLoading ? '…' : metrics?.models.models.length ?? '—' }}</b><small>{{ topModel ? `${topModel.model_provider || 'Modelo'} · ${topModel.model_id}` : 'En el periodo' }}</small><Activity :size="17" /></article>
          <article class="stat-card"><span>Documentos</span><b>{{ totalDocuments }}</b><small>En la base de conocimiento</small><BookOpen :size="17" /></article>
        </div>
        <div class="chart-grid">
          <article class="chart-card"><div><h2>Tareas por día</h2><small>Últimos 14 días</small></div><div v-if="runBars.length" class="bar-chart"><div v-for="(value, index) in runBars" :key="index" class="bar-column"><span>{{ value }}</span><div :style="{ height: barHeight(value, runBars) }"></div></div></div><p v-else class="chart-empty">Sin datos de tareas todavía.</p></article>
          <article class="chart-card"><div><h2>Consumo de tokens</h2><small>Últimos 14 días · sin estimar costos</small></div><div v-if="tokenBars.length" class="bar-chart token-bars"><div v-for="(value, index) in tokenBars" :key="index" class="bar-column"><span>{{ value.toLocaleString() }}</span><div :style="{ height: barHeight(value, tokenBars) }"></div></div></div><p v-else class="chart-empty">Sin datos de tokens todavía.</p></article>
        </div>
        <article class="activity-table"><div class="table-title"><div><h2>Documentos de conocimiento</h2><small>Estado de procesamiento en AgentOS</small></div><BookOpen :size="18" /></div><p v-if="knowledgeError" class="knowledge-error">{{ knowledgeError }}</p><div v-else-if="documents.length" class="table-rows"><div v-for="document in documents" :key="document.id"><span><b>{{ document.name || 'Documento sin nombre' }}</b><small>{{ document.type || 'Archivo' }}{{ document.size ? ` · ${document.size} bytes` : '' }}</small><small v-if="document.status_message">{{ document.status_message }}</small></span><span class="document-status" :class="`status-${(document.status || 'pending').toLowerCase()}`">{{ document.status || 'pendiente' }}</span></div></div><p v-else class="chart-empty">Todavía no hay documentos cargados.</p></article>
        <article class="activity-table"><div class="table-title"><div><h2>Conversaciones recientes</h2><small>Selecciona una para retomarla</small></div><MessageCircle :size="18" /></div><div v-if="sessions.length" class="table-rows"><button v-for="session in sessions.slice(0, 8)" :key="session.session_id" type="button" @click="openSession(session)"><b>{{ session.session_name || 'Conversación sin título' }}</b><small>{{ formatDate(session.updated_at || session.created_at) }}</small></button></div><p v-else class="chart-empty">Aún no hay sesiones registradas.</p></article>
        <p class="activity-note">Las cifras corresponden a datos agregados disponibles en AgentOS. Los costos no se estiman porque no hay una tarifa por token configurada.</p>
      </section>
    </main>
  </div>
</template>
