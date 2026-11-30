"""Builds the agent for this deployment from environment variables.

DEPLOYMENT picks the backends:
  cloud   - Azure AI Search + Cosmos DB (public clients, e.g. Northstar)
  on-prem - local SQLite search + storage (data stays on the client's server)
  demo    - every client on Azure, for development and demos with sample data
LLM_PROVIDER picks the model: "azure" (Foundry) or "openai-compatible" (local server).
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from app.agent import Agent
from app.llm import AzureOpenAILLM, OpenAICompatibleLLM
from app.search import AzureSearchRetriever
from app.store import CosmosStore, InMemoryStore

log = logging.getLogger(__name__)

INSTANCE_DEPLOYMENTS = ("cloud", "on-prem", "demo")


def current_deployment() -> str:
    deployment = os.getenv("DEPLOYMENT", "cloud")
    if deployment not in INSTANCE_DEPLOYMENTS:
        raise RuntimeError(f"DEPLOYMENT must be one of {INSTANCE_DEPLOYMENTS}, got '{deployment}'")
    return deployment


def _require(*names: str) -> None:
    missing = [name for name in names if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")


def _llm_provider() -> str:
    return os.getenv("LLM_PROVIDER", "azure")


def build_llm_from_env():
    temperature = (float(os.environ["AZURE_OPENAI_TEMPERATURE"])
                   if os.getenv("AZURE_OPENAI_TEMPERATURE") else None)
    provider = _llm_provider()
    if provider == "openai-compatible":
        _require("LOCAL_LLM_BASE_URL", "LOCAL_LLM_MODEL")
        return OpenAICompatibleLLM(
            base_url=os.environ["LOCAL_LLM_BASE_URL"],
            model=os.environ["LOCAL_LLM_MODEL"],
            api_key=os.getenv("LOCAL_LLM_API_KEY"),
            temperature=temperature,
        )
    if provider != "azure":
        raise RuntimeError("LLM_PROVIDER must be 'azure' or 'openai-compatible'")
    _require("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT")
    return AzureOpenAILLM(
        endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2025-04-01-preview"),
        temperature=temperature,
    )


def deployment_info() -> dict:
    """What the UI shows about where data and the model live. Kept honest:
    an on-prem instance using a cloud model says so."""
    deployment = os.getenv("DEPLOYMENT", "cloud")
    local_model = _llm_provider() == "openai-compatible"
    model = (f"Local: {os.getenv('LOCAL_LLM_MODEL', '?')}" if local_model
             else f"Azure {os.getenv('AZURE_OPENAI_DEPLOYMENT', '?')}")
    note = ""
    if deployment == "on-prem" and not local_model:
        note = "Demo stand-in: in production this points at a model on the client's own server."
    elif deployment == "demo":
        note = "Demo environment on Azure with sample documents."
    return {
        "deployment": deployment,
        "data_location": "This machine (SQLite)" if deployment == "on-prem" else "Azure UK South",
        "model": model,
        "model_note": note,
    }


def build_agent_from_env(load_env_file: bool = True) -> Agent:
    if load_env_file:
        load_dotenv()
    deployment = current_deployment()

    if deployment == "on-prem":
        from app.config import load_clients
        from app.local import SQLiteRetriever, SQLiteStore, index_clients

        data_dir = Path(os.getenv("LOCAL_DATA_DIR", "data"))
        llm = build_llm_from_env()
        retriever = SQLiteRetriever(data_dir / "search.db")
        index_clients(retriever, load_clients(deployment="on-prem"))  # rebuilt from kb/ each start
        return Agent(llm=llm, retriever=retriever, store=SQLiteStore(data_dir / "records.db"))

    _require("AZURE_SEARCH_ENDPOINT", "AZURE_SEARCH_KEY")
    llm = build_llm_from_env()
    retriever = AzureSearchRetriever(
        endpoint=os.environ["AZURE_SEARCH_ENDPOINT"], key=os.environ["AZURE_SEARCH_KEY"]
    )
    if os.getenv("COSMOS_ENDPOINT") and os.getenv("COSMOS_KEY"):
        store = CosmosStore(os.environ["COSMOS_ENDPOINT"], os.environ["COSMOS_KEY"])
    else:
        log.warning("COSMOS_ENDPOINT/COSMOS_KEY not set: using in-memory store")
        store = InMemoryStore()
    return Agent(llm=llm, retriever=retriever, store=store)
