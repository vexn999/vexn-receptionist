"""Retrieval from Azure AI Search (one index per client)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Passage:
    source: str
    title: str
    content: str


class Retriever(Protocol):
    def search(self, index: str, query: str, top: int = 3) -> list[Passage]: ...


class AzureSearchRetriever:
    def __init__(self, endpoint: str, key: str):
        from azure.core.credentials import AzureKeyCredential

        self._endpoint = endpoint
        self._credential = AzureKeyCredential(key)
        self._clients: dict = {}

    def _client(self, index: str):
        if index not in self._clients:
            from azure.search.documents import SearchClient

            self._clients[index] = SearchClient(self._endpoint, index, self._credential)
        return self._clients[index]

    def search(self, index: str, query: str, top: int = 3) -> list[Passage]:
        results = self._client(index).search(
            search_text=query, top=top, select=["source", "title", "content"]
        )
        return [Passage(r["source"], r["title"], r["content"]) for r in results]
