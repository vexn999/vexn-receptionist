"""Builds the real Azure-backed agent from environment variables."""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv

from app.agent import Agent
from app.llm import AzureOpenAILLM
from app.search import AzureSearchRetriever
from app.store import CosmosStore, InMemoryStore

log = logging.getLogger(__name__)

REQUIRED_ENV = [
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_DEPLOYMENT",
    "AZURE_SEARCH_ENDPOINT",
    "AZURE_SEARCH_KEY",
]


def build_agent_from_env() -> Agent:
    load_dotenv()
    missing = [name for name in REQUIRED_ENV if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")

    llm = AzureOpenAILLM(
        endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2025-04-01-preview"),
        temperature=float(os.environ["AZURE_OPENAI_TEMPERATURE"])
        if os.getenv("AZURE_OPENAI_TEMPERATURE") else None,
    )
    retriever = AzureSearchRetriever(
        endpoint=os.environ["AZURE_SEARCH_ENDPOINT"], key=os.environ["AZURE_SEARCH_KEY"]
    )
    if os.getenv("COSMOS_ENDPOINT") and os.getenv("COSMOS_KEY"):
        store = CosmosStore(os.environ["COSMOS_ENDPOINT"], os.environ["COSMOS_KEY"])
    else:
        log.warning("COSMOS_ENDPOINT/COSMOS_KEY not set: using in-memory store")
        store = InMemoryStore()
    return Agent(llm=llm, retriever=retriever, store=store)
