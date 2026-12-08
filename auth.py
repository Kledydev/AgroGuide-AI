"""Email/password accounts for the AgroGuide AI demo application."""

import base64
from contextlib import closing
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

router = APIRouter(prefix="/auth", tags=["authentication"])
AUTH_DB = Path(os.getenv("AUTH_DB", "./data/accounts.db"))
TOKEN_TTL_SECONDS = 60 * 60 * 12


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)
    name: str | None = Field(default=None, min_length=2, max_length=80)


def _db() -> sqlite3.Connection:
    AUTH_DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(AUTH_DB, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )"""
    )
    return connection


def _hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _issue_token(user: sqlite3.Row) -> str:
    secret = os.getenv("AUTH_SECRET", "").encode()
    if len(secret) < 32:
        raise HTTPException(status_code=500, detail="AUTH_SECRET debe tener al menos 32 caracteres")
    now = int(time.time())
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps({
        "sub": user["id"], "email": user["email"], "name": user["name"],
        "iat": now, "exp": now + TOKEN_TTL_SECONDS
    }, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode()
    signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(signature)}"


def _user_response(user: sqlite3.Row) -> dict[str, str]:
    return {"id": user["id"], "email": user["email"], "name": user["name"]}


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(credentials: Credentials):
    email = str(credentials.email).strip().lower()
    salt = secrets.token_bytes(16)
    user = (str(uuid4()), email, (credentials.name or email.split("@")[0]).strip(),
            _hash_password(credentials.password, salt).hex(), salt.hex(), int(time.time()))
    try:
        with closing(_db()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO users (id,email,name,password_hash,password_salt,created_at) VALUES (?,?,?,?,?,?)",
                    user,
                )
                row = connection.execute("SELECT * FROM users WHERE id = ?", (user[0],)).fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo")
    return {"access_token": _issue_token(row), "token_type": "bearer", "user": _user_response(row)}


@router.post("/login")
def login(credentials: Credentials):
    email = str(credentials.email).strip().lower()
    with closing(_db()) as connection:
        row = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos")
    expected = bytes.fromhex(row["password_hash"])
    actual = _hash_password(credentials.password, bytes.fromhex(row["password_salt"]))
    if not hmac.compare_digest(expected, actual):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos")
    return {"access_token": _issue_token(row), "token_type": "bearer", "user": _user_response(row)}
