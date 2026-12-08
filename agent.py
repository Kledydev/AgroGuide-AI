# AgroGuide AI - Agente agricola con Agno + AgentOS
# Framework: Agno | Modelo: Google Gemini | Base vectorial: Qdrant

import os

import requests
from dotenv import load_dotenv

from agno.agent import Agent
from agno.knowledge.embedder.google import GeminiEmbedder
from agno.knowledge.knowledge import Knowledge
from agno.models.google import Gemini
from agno.tools import tool
from agno.tools.duckduckgo import DuckDuckGoTools
from agno.vectordb.qdrant import Qdrant

from rag import crear_buscar_documentos

load_dotenv()

# ============================================
# Base de datos vectorial (Qdrant)
# ============================================

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "agroguide_db")

embedder = GeminiEmbedder(id="gemini-embedding-001", dimensions=1536)

vector_db = Qdrant(
    collection=QDRANT_COLLECTION,
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY,
    embedder=embedder,
)

try:
    vector_db.client.get_collections()
except Exception as exc:
    raise RuntimeError(
        f"No se pudo conectar con Qdrant en {QDRANT_URL}. "
        "Ejecuta 'docker compose up -d' o define QDRANT_URL y QDRANT_API_KEY "
        "con los datos de tu cluster de Qdrant Cloud."
    ) from exc

# ============================================
# Herramientas externas reales
# ============================================


@tool
def geocodificar(lugar: str) -> str:
    """Obtiene coordenadas y pais de un lugar (ciudad, region o pais) usando Open-Meteo."""
    try:
        respuesta = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": lugar, "count": 5, "language": "es", "format": "json"},
            timeout=15,
        )
        respuesta.raise_for_status()
        resultados = respuesta.json().get("results") or []
        if not resultados:
            return f"No se encontraron coordenadas para '{lugar}'."
        lineas = [f"Coincidencias para '{lugar}':"]
        for item in resultados:
            nombre = ", ".join(
                parte for parte in (item.get("name"), item.get("admin1"), item.get("country")) if parte
            )
            lineas.append(
                f"- {nombre}: lat={item['latitude']}, lon={item['longitude']} "
                f"(pais={item.get('country')}, region={item.get('admin1')})"
            )
        return "\n".join(lineas)
    except Exception as exc:
        return f"Error al geocodificar '{lugar}': {exc}"


@tool
def clima_actual(latitud: float, longitud: float, lugar: str = "") -> str:
    """Consulta el clima actual (temperatura, humedad, lluvia y viento) con Open-Meteo."""
    try:
        respuesta = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitud,
                "longitude": longitud,
                "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
                "timezone": "auto",
            },
            timeout=15,
        )
        respuesta.raise_for_status()
        actual = respuesta.json().get("current") or {}
        etiqueta = f" en {lugar}" if lugar else ""
        return (
            f"Clima actual{etiqueta}: temperatura {actual.get('temperature_2m')} C, "
            f"humedad {actual.get('relative_humidity_2m')}%, "
            f"precipitacion {actual.get('precipitation')} mm, "
            f"viento {actual.get('wind_speed_10m')} km/h "
            f"(codigo meteorologico {actual.get('weather_code')})."
        )
    except Exception as exc:
        return f"Error al consultar el clima: {exc}"


buscar_documentos = crear_buscar_documentos(vector_db)

# ============================================
# Conocimiento y agente
# ============================================

knowledge = Knowledge(
    name="AgroGuide Knowledge",
    description="Documentos agricolas cargados por los usuarios",
    vector_db=vector_db,
)

# Qdrant Cloud en modo estricto exige indices para filtrar por payload.
# Se crean de forma idempotente al arrancar.
for _field in (
    "content_id",
    "content_hash",
    "name",
    "meta_data.pais",
    "meta_data.region",
    "meta_data.cultivo",
):
    try:
        vector_db.client.create_payload_index(
            collection_name=QDRANT_COLLECTION,
            field_name=_field,
            field_schema="keyword",
        )
    except Exception as exc:  # El indice ya existe o el servidor lo rechaza.
        print(f"Aviso: no se pudo crear el indice '{_field}' en Qdrant: {exc}")

agroguide = Agent(
    model=Gemini(id="gemini-3.5-flash-lite"),
    name="AgroGuide",
    role="Asistente agricola informativo para productores, tecnicos y estudiantes",
    instructions=[
        "Eres AgroGuide AI, un asistente agricola informativo y global.",
        "Responde siempre en el idioma en que escribe el usuario.",
        "Si el mensaje empieza con una linea con formato "
        "'[Contexto geografico: Pais: <pais> | Region: <region>]', usa esos valores como pais y "
        "region al llamar a buscar_documentos. Si no hay region, busca solo por pais.",
        "Ten en cuenta el pais y la region indicados en el contexto de cada consulta.",
        "Antes de responder sobre cultivos, plagas, fertilizacion, riego, suelos o practicas, "
        "usa la herramienta buscar_documentos para recuperar evidencia de los documentos cargados.",
        "Si no hay documentos para la region exacta, busca a nivel de pais y luego informacion general; "
        "indica claramente el nivel de la fuente.",
        "Usa geocodificar y clima_actual cuando la pregunta dependa del clima o la ubicacion.",
        "Usa la busqueda web solo para informacion reciente que no este en los documentos.",
        "Cita el documento de origen y la region de cada dato recuperado.",
        "Distingue con claridad entre informacion documentada y recomendaciones generales.",
        "Si no tienes informacion suficiente, dilo y sugiere consultar a un especialista local.",
        "No inventes dosis de pesticidas, fertilizantes ni productos quimicos; si no hay fuente "
        "confiable, recomienda validacion tecnica local.",
    ],
    tools=[
        buscar_documentos,
        geocodificar,
        clima_actual,
        DuckDuckGoTools(enable_search=True, enable_news=True, fixed_max_results=5),
    ],
    markdown=True,
)


if __name__ == "__main__":
    print("=" * 60)
    print("  AgroGuide AI - Asistente agricola")
    print("  Escribe 'salir' para terminar")
    print("=" * 60)
    while True:
        pregunta = input("\nTu pregunta: ")
        if pregunta.lower() in ["salir", "exit", "quit"]:
            print("Hasta luego!")
            break
        agroguide.print_response(pregunta, stream=True)
