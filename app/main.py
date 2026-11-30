"""FastAPI app: one endpoint per client receptionist."""

from __future__ import annotations

import logging
import os
import secrets
import uuid
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.agent import Agent
from app.config import ClientConfig, load_clients

log = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


class Message(BaseModel):
    role: Literal["user", "assistant"]  # callers can't inject system messages
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[Message] = Field(default_factory=list, max_length=20)
    conversation_id: str | None = Field(default=None, max_length=64)


class ChatResponse(BaseModel):
    reply: str
    sources: list[str]
    actions: list[dict]
    handoff: bool
    conversation_id: str


def create_app(agent: Agent | None = None,
               clients: dict[str, ClientConfig] | None = None,
               admin_key: str | None = None,
               deployment: str | None = None,
               info: dict | None = None) -> FastAPI:
    deployment = deployment or os.getenv("DEPLOYMENT", "cloud")
    if clients is None:
        # A cloud instance never serves on-prem clients; "demo" serves everyone.
        clients = load_clients(deployment=None if deployment == "demo" else deployment)
    admin_key = admin_key if admin_key is not None else os.getenv("ADMIN_KEY", "")
    state: dict = {"agent": agent}

    def get_agent() -> Agent:
        if state["agent"] is None:  # build lazily so tests/imports don't need Azure
            from app.factory import build_agent_from_env

            state["agent"] = build_agent_from_env()
        return state["agent"]

    def get_client(client_id: str) -> ClientConfig:
        client = clients.get(client_id)
        if client is None:
            raise HTTPException(status_code=404, detail="Unknown client")
        return client

    app = FastAPI(title="VEXN Receptionist", version="0.1.0")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/staff", include_in_schema=False)
    def staff():
        return FileResponse(STATIC_DIR / "staff.html")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/info")
    def deployment_info():
        if info is not None:
            return info
        from app.factory import deployment_info as from_env

        return from_env()

    @app.get("/clients")
    def list_clients():
        return [
            {"client_id": c.client_id, "display_name": c.display_name, "bot_name": c.bot_name,
             "internal": c.internal, "deployment": c.deployment}
            for c in clients.values()
        ]

    @app.post("/chat/{client_id}", response_model=ChatResponse)
    def chat(client_id: str, request: ChatRequest):
        client = get_client(client_id)
        conversation_id = request.conversation_id or uuid.uuid4().hex
        try:
            result = get_agent().chat(
                client,
                request.message,
                [m.model_dump() for m in request.history],
                conversation_id,
            )
        except Exception:
            log.exception("Chat failed for client %s", client_id)
            raise HTTPException(status_code=502, detail="The assistant is unavailable right now.")
        return ChatResponse(conversation_id=conversation_id, **result.__dict__)

    @app.get("/clients/{client_id}/records")
    def list_records(client_id: str, x_admin_key: str = Header(default="")):
        get_client(client_id)
        if not admin_key or not secrets.compare_digest(x_admin_key, admin_key):
            raise HTTPException(status_code=403, detail="Forbidden")
        return get_agent().store.list(client_id)

    return app


load_dotenv()  # before create_app() so ADMIN_KEY from .env is seen
app = create_app()
