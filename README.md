# AgroGuide AI

Asistente agrícola inteligente construido con **Agno + AgentOS**, una interfaz propia en **Vue 3**,
una base vectorial real (**Qdrant**) y herramientas externas que devuelven datos reales.

El usuario elige un **país** y una **región/provincia/estado**; el agente adapta sus respuestas a ese
contexto, recupera pasajes de los documentos que el usuario cargó y complementa con clima,
geocodificación y búsqueda web.

> Proyecto académico de la Práctica #2. No sustituye la asistencia de un ingeniero agrónomo o
> técnico local.

---

## 1. Funcionalidades

- Registro, login y logout con JWT.
- Sesiones persistentes: crear, listar, abrir, renombrar y eliminar.
- Chat con streaming (SSE) e historial de conversaciones.
- Selector de país y región que viaja como contexto en cada consulta.
- Carga de documentos PDF, DOCX, TXT, MD y CSV desde la interfaz.
- Metadatos por documento: `pais`, `region`, `cultivo`, `idioma`, `categoria`.
- RAG con chunking, embeddings y filtros geográficos.
- Herramientas reales:
  - `buscar_documentos(consulta, pais, region, cultivo)` — RAG filtrado.
  - `geocodificar(lugar)` — Open-Meteo Geocoding.
  - `clima_actual(latitud, longitud, lugar)` — Open-Meteo.
  - `DuckDuckGoTools` — búsqueda y noticias web.
- Panel de actividad con métricas de AgentOS (runs, tokens, modelos y documentos).
- Aislamiento por usuario (`user_isolation=True`).

---

## 2. Stack

| Capa | Tecnología |
|---|---|
| Framework de agentes | Agno 3.3.0 |
| API / servidor | AgentOS + FastAPI + Uvicorn |
| Modelo | Google Gemini (`gemini-3.5-flash-lite`) |
| Embeddings | `gemini-embedding-001` (1536 dimensiones) |
| Base vectorial | Qdrant Cloud o Qdrant local |
| Base relacional | SQLite de AgentOS (`data/`) |
| Frontend | Vue 3 + TypeScript + Vite + Tailwind CSS |
| Autenticación | JWT HS256 + PBKDF2-SHA256 |
| Herramientas | Open-Meteo + DuckDuckGo |

---

## 3. Requisitos de la práctica

| Requisito | Implementación |
|---|---|
| Backend con Agno y AgentOS | `agent.py`, `server.py`; API REST visible en `/docs`. |
| Interfaz propia que consume la API | `frontend/` con Vue 3; no usa la UI por defecto de Agno. |
| Registro/login, sesiones, runs, historial, renombrar y eliminar | `auth.py`, `App.vue`, endpoints de AgentOS. |
| Base vectorial real y persistente | Qdrant (Cloud o Docker), colección `agroguide_db`. |
| Chunking y embeddings | `RecursiveChunker` de 800 caracteres con solapamiento de 120; Gemini Embedder. |
| Al menos una herramienta de Agno | `DuckDuckGoTools` + tools propias de clima, geocodificación y RAG. |
| RAG por país/región | Tool `buscar_documentos` con filtros de payload en Qdrant. |

---

## 4. Arquitectura

```text
┌──────────────────────────────┐
│  Vue 3 (Vite)                │
│  - auth, sesiones, chat      │
│  - selector país/región      │
│  - carga de documentos       │
└──────────────┬───────────────┘
               │ REST / SSE
┌──────────────▼───────────────┐
│  AgentOS + FastAPI           │
│  - JWT y scopes              │
│  - sesiones y métricas       │
│  - /knowledge/content        │
└──────────────┬───────────────┘
               │
┌──────────────▼───────────────┐        ┌─────────────────────┐
│  Agente AgroGuide            │───────▶│  Open-Meteo         │
│  - instrucciones agrícolas   │        │  DuckDuckGo         │
│  - tools propias             │        └─────────────────────┘
└──────────────┬───────────────┘
               │ embeddings + filtros
┌──────────────▼───────────────┐
│  Qdrant                      │
│  colección agroguide_db      │
│  payload: pais, region, etc. │
└──────────────────────────────┘
```

---

## 5. Estructura

```text
AgroGuide-AI/
├── agent.py               # Agente, tools, Knowledge y Qdrant
├── rag.py                 # Tool buscar_documentos con filtros geográficos
├── geo.py                 # Catálogo de países/regiones y proxy geográfico
├── auth.py                # Registro/login y JWT
├── server.py              # AgentOS, scopes, CORS y /health
├── requirements.txt
├── docker-compose.yml     # Qdrant local opcional
├── .env.example
├── docs/
│   └── ejemplos/          # Documentos de demostración
└── frontend/
    ├── src/App.vue
    ├── src/api.ts
    ├── src/style.css
    ├── index.html
    └── package.json
```

---

## 6. Puesta en marcha

### 6.1 Requisitos previos

- Python 3.11 o 3.12.
- Node.js 20+ y `pnpm`.
- Una API key de Google AI Studio: <https://aistudio.google.com/apikey>.
- Qdrant Cloud (recomendado) o Docker para Qdrant local.

### 6.2 Variables de entorno

```powershell
Copy-Item .env.example .env
```

Completa en `.env`:

```env
GOOGLE_API_KEY=...
AUTH_SECRET=...                  # 32+ caracteres
QDRANT_URL=https://...           # o http://localhost:6333
QDRANT_API_KEY=...               # vacío si usas Qdrant local
QDRANT_COLLECTION=agroguide_db
FRONTEND_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Genera `AUTH_SECRET` con:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 6.3 Qdrant

**Opción A — Qdrant Cloud (recomendado para la entrega):** crea un cluster gratuito, copia la URL
y la API key en `.env`.

**Opción B — Qdrant local con Docker:**

```powershell
docker compose up -d
```

La colección y los índices de payload (`content_id`, `content_hash`, `name`, `meta_data.pais`,
`meta_data.region`, `meta_data.cultivo`) se crean automáticamente al arrancar el backend.

### 6.4 Backend

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python server.py
```

- API: <http://127.0.0.1:7777>
- Documentación: <http://127.0.0.1:7777/docs>
- Health: <http://127.0.0.1:7777/health>

### 6.5 Frontend

```powershell
cd frontend
pnpm install
pnpm dev
```

Abre <http://127.0.0.1:5173>. Vite redirige `/api` al backend en el puerto 7777.

Para apuntar a otro backend, crea `frontend/.env.local`:

```env
VITE_API_URL=https://mi-backend.onrender.com
```

---

## 7. Cómo se usa

1. Crea una cuenta e inicia sesión.
2. En la barra inferior del chat elige un **país** y, si quieres, una **región**.
3. Abre **Base de conocimiento**, escribe el cultivo (opcional) y carga un documento.
   El documento se guarda con el país, la región y el cultivo seleccionados.
4. Espera a que el estado cambie a `completed`.
5. Pregunta, por ejemplo:
   - «¿Qué riego necesita el maíz en Manabí?»
   - «¿Cuál es el clima actual en mi región?»
   - «Resume las recomendaciones de sanidad vegetal del documento.»
6. Revisa el historial, renombra o elimina conversaciones desde la barra lateral.

Los documentos de `docs/ejemplos/` sirven para probar el RAG. Puedes subirlos tal cual.

---

## 8. RAG y filtros geográficos

1. El documento se sube con `metadata = { pais, region, cultivo, idioma, categoria }`.
2. `RecursiveChunker` lo divide en fragmentos de 800 caracteres con 120 de solapamiento.
3. `GeminiEmbedder` genera vectores de 1536 dimensiones.
4. Qdrant guarda cada fragmento con su `meta_data` y el `user_id` del propietario.
5. La tool `buscar_documentos` intenta, en orden:
   - país + región + cultivo,
   - país + región,
   - país + cultivo,
   - solo país,
   - búsqueda general.
6. Si no hay coincidencias, devuelve un mensaje explícito para que el agente no invente datos.
7. El agente cita el documento y la ubicación de cada pasaje recuperado.

El contexto geográfico se envía al agente como prefijo del mensaje:

```text
[Contexto geografico: Pais: Ecuador | Region: Manabi]

¿Qué riego necesita el maíz?
```

---

## 9. Endpoints principales

| Método | Ruta | Uso |
|---|---|---|
| POST | `/auth/register` | Crear cuenta. |
| POST | `/auth/login` | Iniciar sesión. |
| GET | `/geo/countries` | Catálogo de países. |
| GET | `/geo/regions?pais=EC` | Regiones de un país. |
| GET | `/agents` | Agentes registrados. |
| POST | `/agents/agroguide/runs` | Ejecutar el agente (stream o JSON). |
| GET | `/sessions` | Listar sesiones. |
| GET | `/sessions/{id}/runs` | Historial de una sesión. |
| POST | `/sessions/{id}/rename` | Renombrar sesión. |
| DELETE | `/sessions/{id}` | Eliminar sesión. |
| POST | `/knowledge/content` | Subir documento con metadatos. |
| GET | `/knowledge/content` | Listar documentos y estado. |
| DELETE | `/knowledge/content/{id}` | Eliminar documento. |
| GET | `/os/metrics/*` | Métricas de runs, tokens y modelos. |

La referencia completa está en `/docs` (OpenAPI).

---

## 10. Seguridad

- Contraseñas con PBKDF2-SHA256, sal aleatoria y 310 000 iteraciones.
- JWT HS256 firmado con `AUTH_SECRET`; expiración de 12 horas.
- `user_isolation=True`: cada usuario solo ve sus sesiones y documentos.
- Scopes de AgentOS limitados al rol `member`.
- Validación de extensión de archivos en el frontend y en AgentOS.
- Secretos solo en `.env`; `.env` está fuera de Git.
- El agente no inventa dosis de productos químicos; recomienda validación técnica local.

---

## 11. Despliegue

### Backend en Render

- Build command: `pip install -r requirements.txt`
- Start command: `python server.py`
- Variables: `GOOGLE_API_KEY`, `AUTH_SECRET`, `QDRANT_URL`, `QDRANT_API_KEY`,
  `QDRANT_COLLECTION`, `FRONTEND_ORIGINS`.
- El servicio gratuito puede tardar en despertar (cold start); documentarlo en la entrega.

### Frontend en Vercel

- Root directory: `frontend`
- Build command: `pnpm build`
- Output directory: `dist`
- Variable: `VITE_API_URL=https://tu-backend.onrender.com`

Agrega la URL de Vercel a `FRONTEND_ORIGINS` del backend.

### Persistencia

Qdrant conserva los vectores. En Render, el sistema de archivos es efímero: las cuentas y sesiones
de SQLite pueden perderse al reiniciar. Para una demo es suficiente; para persistencia total usa
un disco persistente o PostgreSQL.

---

## 12. Pruebas realizadas

- Registro y login: OK.
- Carga de un TXT con metadatos de Ecuador/Manabí: estado `completed`.
- Pregunta sobre un dato del documento: el agente llamó a `buscar_documentos` y respondió con el
  dato correcto.
- Pregunta de clima: el agente llamó a `geocodificar` y `clima_actual` y devolvió temperatura,
  humedad y viento reales.
- Aislamiento: un segundo usuario no pudo recuperar documentos del primero.
- `pnpm run build`: compilación correcta.

---

## 13. Limitaciones conocidas

- El catálogo de regiones usa un dataset público; si falla la red, hay un respaldo para algunos
  países.
- El agente depende de la disponibilidad de Google Gemini, Open-Meteo y Qdrant.
- La carga de documentos se procesa en segundo plano; un fallo transitorio de red puede marcar el
  documento como fallido y requerir volver a subirlo.
- No se estiman costos por token.

---

## 14. Créditos

- [Agno](https://github.com/agno-agi/agno) y AgentOS.
- [Qdrant](https://qdrant.tech/).
- [Open-Meteo](https://open-meteo.com/) para clima y geocodificación.
- [countries-states-cities-database](https://github.com/dr5hn/countries-states-cities-database)
  para el catálogo geográfico.
