# server.py - AgentOS (FastAPI) expone AgroGuide AI en http://localhost:7777
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agno.db.sqlite import SqliteDb
from agno.os import AgentOS
from agno.os.authz import READ, RUN, Authorization, Role, UserDirectory

from agent import agroguide, knowledge, vector_db
from auth import router as auth_router
from geo import router as geo_router

Path("data").mkdir(exist_ok=True)
agentos_db = SqliteDb(db_file="./data/agroguide.db")

# AgentOS necesita una base de contenido para metadatos, estados y endpoints
# /knowledge/content. Los embeddings viven en Qdrant.
knowledge.contents_db = agentos_db

auth_secret = os.getenv("AUTH_SECRET", "")
if len(auth_secret) < 32:
    raise RuntimeError("Configura AUTH_SECRET con al menos 32 caracteres en el archivo .env")

member_scopes = READ + RUN + [
    "config:read",
    "knowledge:read",
    "knowledge:write",
    "sessions:delete",
    "metrics:read",
]
member = Role("member", scopes=member_scopes)
authorization = Authorization(
    roles=[member],
    verification_keys=[auth_secret],
    algorithm="HS256",
    excluded_route_paths=["/auth/*", "/geo/*", "/health"],
)

base_app = FastAPI(title="AgroGuide AI API")
base_app.include_router(auth_router)
base_app.include_router(geo_router)

agent_os = AgentOS(
    name="AgroGuide OS",
    description="AgentOS de AgroGuide AI: asistente agricola con RAG geografico y herramientas externas",
    agents=[agroguide],
    knowledge=[knowledge],
    db=agentos_db,
    authorization=authorization,
    user_isolation=True,
    user_directory=UserDirectory(default_role=member),
    base_app=base_app,
)

# Conserva los scopes ya almacenados y agrega los nuevos.
stored_member_scopes = set(authorization.get_role_scopes("member"))
missing_member_scopes = set(member_scopes) - stored_member_scopes
if missing_member_scopes:
    authorization.set_role_scopes(
        "member",
        sorted(stored_member_scopes | set(member_scopes)),
        actor="agroguide-startup",
    )

app = agent_os.get_app()

default_origins = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
allowed_origins = [origin.strip() for origin in os.getenv("FRONTEND_ORIGINS", default_origins).split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "agent": "AgroGuide", "vector_db": vector_db.collection}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "7777")))
