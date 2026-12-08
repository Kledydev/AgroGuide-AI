"""Recuperacion RAG con filtros geograficos para AgroGuide AI."""

from typing import Any, Dict, List

from agno.knowledge.document.base import Document
from agno.run.base import RunContext
from agno.tools import tool
from agno.vectordb.qdrant import Qdrant

MAX_RESULTS = 6


def _formatear(docs: List[Document]) -> str:
    partes = []
    for indice, doc in enumerate(docs, 1):
        meta = doc.meta_data or {}
        fuente = doc.name or "documento"
        ubicacion = ", ".join(
            str(meta.get(campo)) for campo in ("pais", "region") if meta.get(campo)
        ) or "sin ubicacion"
        cultivo = meta.get("cultivo") or "general"
        partes.append(
            f"[{indice}] Fuente: {fuente} | Ubicacion: {ubicacion} | Cultivo: {cultivo}\n"
            f"{doc.content.strip()}"
        )
    return "\n\n".join(partes)


def crear_buscar_documentos(vector_db: Qdrant):
    @tool
    def buscar_documentos(
        consulta: str,
        pais: str = "",
        region: str = "",
        cultivo: str = "",
        run_context: RunContext | None = None,
    ) -> str:
        """Busca pasajes agricolas en los documentos cargados.

        Filtra por pais, region y cultivo cuando se indican. Si no hay documentos
        para la region exacta, amplia la busqueda al pais y luego a lo general.
        Devuelve los pasajes con su documento de origen para poder citarlos.
        """
        user_id = getattr(run_context, "user_id", None)

        base: Dict[str, Any] = {}
        if pais:
            base["pais"] = pais
        if region:
            base["region"] = region
        if cultivo:
            base["cultivo"] = cultivo

        candidatos: List[Dict[str, Any]] = []
        if base:
            candidatos.append(dict(base))
            sin_cultivo = {k: v for k, v in base.items() if k != "cultivo"}
            sin_region = {k: v for k, v in base.items() if k != "region"}
            if sin_cultivo != base:
                candidatos.append(sin_cultivo)
            if sin_region != base:
                candidatos.append(sin_region)
            if "pais" in base:
                candidatos.append({"pais": base["pais"]})
        candidatos.append({})

        # Deduplica conservando el orden: pais+region+cultivo -> pais+region ->
        # pais+cultivo -> pais -> busqueda general.
        intentos: List[Dict[str, Any]] = []
        vistos_filtros = set()
        for filtros in candidatos:
            clave = tuple(sorted(filtros.items()))
            if clave not in vistos_filtros:
                vistos_filtros.add(clave)
                intentos.append(filtros)

        vistos = set()
        encontrados: List[Document] = []
        for filtros in intentos:
            try:
                lote = vector_db.search(
                    consulta,
                    limit=MAX_RESULTS,
                    filters=filtros or None,
                    user_id=user_id,
                )
            except Exception as exc:
                return f"Error al consultar la base documental: {exc}"

            for doc in lote:
                clave = getattr(doc, "id", None) or (doc.name, (doc.content or "")[:120])
                if clave in vistos:
                    continue
                vistos.add(clave)
                encontrados.append(doc)
            if encontrados:
                break

        if not encontrados:
            return (
                "No se encontraron documentos agricolas cargados para esa consulta. "
                "Indica al usuario que suba documentos o que la respuesta se basara en "
                "conocimiento general."
            )

        return "Pasajes recuperados de los documentos del usuario:\n\n" + _formatear(encontrados)

    return buscar_documentos
