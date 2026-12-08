"""Catalogo geografico ampliable: paises y divisiones administrativas."""

import json
import time
from pathlib import Path
from typing import Any, Dict, List

import requests
from fastapi import APIRouter, Query

router = APIRouter(prefix="/geo", tags=["geografia"])

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
COUNTRIES_CACHE = DATA_DIR / "countries.json"
STATES_CACHE = DATA_DIR / "states.json"
CACHE_TTL = 7 * 24 * 3600

COUNTRIES_URL = (
    "https://raw.githubusercontent.com/dr5hn/countries-states-cities-database/"
    "master/json/countries.json"
)
STATES_URL = (
    "https://raw.githubusercontent.com/dr5hn/countries-states-cities-database/"
    "master/json/states.json"
)

# Nombres en espanol para los paises mas usados; el resto conserva el nombre del dataset.
NOMBRES_ES = {
    "AR": "Argentina", "BO": "Bolivia", "BR": "Brasil", "CL": "Chile",
    "CO": "Colombia", "CR": "Costa Rica", "CU": "Cuba", "DO": "Republica Dominicana",
    "EC": "Ecuador", "ES": "Espana", "GT": "Guatemala", "HN": "Honduras",
    "MX": "Mexico", "NI": "Nicaragua", "PA": "Panama", "PE": "Peru",
    "PY": "Paraguay", "SV": "El Salvador", "US": "Estados Unidos",
    "UY": "Uruguay", "VE": "Venezuela", "RU": "Rusia", "PT": "Portugal",
    "FR": "Francia", "DE": "Alemania", "IT": "Italia", "CN": "China",
    "IN": "India", "JP": "Japon", "AU": "Australia", "CA": "Canada",
}

# Respaldo minimo si no hay internet la primera vez.
FALLBACK_COUNTRIES = [
    {"code": "AR", "name": "Argentina", "region": "Americas"},
    {"code": "BO", "name": "Bolivia", "region": "Americas"},
    {"code": "BR", "name": "Brasil", "region": "Americas"},
    {"code": "CL", "name": "Chile", "region": "Americas"},
    {"code": "CO", "name": "Colombia", "region": "Americas"},
    {"code": "CR", "name": "Costa Rica", "region": "Americas"},
    {"code": "EC", "name": "Ecuador", "region": "Americas"},
    {"code": "ES", "name": "Espana", "region": "Europe"},
    {"code": "MX", "name": "Mexico", "region": "Americas"},
    {"code": "PE", "name": "Peru", "region": "Americas"},
    {"code": "PY", "name": "Paraguay", "region": "Americas"},
    {"code": "RU", "name": "Rusia", "region": "Europe"},
    {"code": "US", "name": "Estados Unidos", "region": "Americas"},
    {"code": "UY", "name": "Uruguay", "region": "Americas"},
    {"code": "VE", "name": "Venezuela", "region": "Americas"},
]

FALLBACK_REGIONS = {
    "EC": ["Azuay", "Bolivar", "Canar", "Carchi", "Chimborazo", "Cotopaxi", "El Oro",
           "Esmeraldas", "Galapagos", "Guayas", "Imbabura", "Loja", "Los Rios",
           "Manabi", "Morona Santiago", "Napo", "Orellana", "Pastaza", "Pichincha",
           "Santa Elena", "Santo Domingo de los Tsachilas", "Sucumbios", "Tungurahua",
           "Zamora Chinchipe"],
    "CO": ["Antioquia", "Atlantico", "Bolivar", "Boyaca", "Caldas", "Cundinamarca",
           "Huila", "Magdalena", "Narino", "Quindio", "Risaralda", "Santander",
           "Tolima", "Valle del Cauca"],
    "BR": ["Sao Paulo", "Rio de Janeiro", "Minas Gerais", "Bahia", "Parana",
           "Rio Grande do Sul", "Pernambuco", "Ceara", "Goias", "Mato Grosso"],
    "ES": ["Andalucia", "Aragon", "Asturias", "Canarias", "Cantabria",
           "Castilla-La Mancha", "Castilla y Leon", "Cataluna", "Comunidad Valenciana",
           "Extremadura", "Galicia", "Madrid", "Murcia", "Navarra", "Pais Vasco"],
    "MX": ["Jalisco", "Nuevo Leon", "Puebla", "Sonora", "Sinaloa", "Veracruz",
           "Yucatan", "Chiapas", "Oaxaca", "Michoacan"],
    "PE": ["Lima", "Arequipa", "Cusco", "La Libertad", "Piura", "Junin",
           "Puno", "Cajamarca", "Lambayeque", "Ica"],
    "RU": ["Moscu", "San Petersburgo", "Novosibirsk", "Siberia", "Krasnodar",
           "Rostov", "Tatarstan", "Bashkortostan"],
}


def _leer_cache(path: Path) -> Any | None:
    try:
        if path.exists() and time.time() - path.stat().st_mtime < CACHE_TTL:
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _descargar(path: Path, url: str, timeout: int = 30) -> Any:
    cacheado = _leer_cache(path)
    if cacheado is not None:
        return cacheado
    try:
        respuesta = requests.get(url, timeout=timeout)
        respuesta.raise_for_status()
        datos = respuesta.json()
        if not isinstance(datos, list):
            raise ValueError("La fuente geografica no devolvio una lista")
        path.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
        return datos
    except Exception:
        if path.exists():
            datos = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(datos, list):
                return datos
        raise


@router.get("/countries")
def listar_paises() -> Dict[str, Any]:
    """Devuelve los paises disponibles con su codigo ISO de dos letras."""
    try:
        datos = _descargar(COUNTRIES_CACHE, COUNTRIES_URL)
        paises = []
        for item in datos:
            codigo = item.get("iso2")
            if codigo and item.get("name"):
                paises.append({
                    "code": codigo,
                    "name": NOMBRES_ES.get(codigo, item["name"]),
                    "region": item.get("region") or item.get("subregion"),
                })
        paises.sort(key=lambda p: p["name"])
        return {"data": paises, "source": "dataset"}
    except Exception:
        return {"data": FALLBACK_COUNTRIES, "source": "fallback"}


@router.get("/regions")
def listar_regiones(pais: str = Query(..., min_length=2, max_length=2)) -> Dict[str, Any]:
    """Devuelve provincias/estados de un pais a partir de su codigo ISO."""
    codigo = pais.upper()
    try:
        datos = _descargar(STATES_CACHE, STATES_URL)
        regiones: List[str] = sorted({
            item.get("name")
            for item in datos
            if str(item.get("country_code", "")).upper() == codigo and item.get("name")
        })
        if regiones:
            return {"data": regiones, "source": "dataset"}
    except Exception:
        pass
    return {"data": FALLBACK_REGIONS.get(codigo, []), "source": "fallback"}
