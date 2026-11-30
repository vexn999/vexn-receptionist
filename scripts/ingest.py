"""Uploads each client's knowledge base to its own Azure AI Search index.

Usage:  python -m scripts.ingest            # all clients
        python -m scripts.ingest northstar  # one client
"""

from __future__ import annotations

import os
import sys

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchableField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
)
from dotenv import load_dotenv

from app.chunking import chunk_markdown
from app.config import DEFAULT_CLIENTS_DIR, load_clients


def build_index(name: str) -> SearchIndex:
    return SearchIndex(
        name=name,
        fields=[
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="source", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="title", type=SearchFieldDataType.String,
                            analyzer_name="en.microsoft"),
            SearchableField(name="content", type=SearchFieldDataType.String,
                            analyzer_name="en.microsoft"),
        ],
    )


def main(only: list[str]) -> None:
    load_dotenv()
    endpoint = os.environ["AZURE_SEARCH_ENDPOINT"]
    credential = AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"])
    index_client = SearchIndexClient(endpoint, credential)

    for client in load_clients().values():
        if only and client.client_id not in only:
            continue
        kb_dir = DEFAULT_CLIENTS_DIR / client.client_id / "kb"
        docs = []
        for path in sorted(kb_dir.glob("*.md")):
            docs.extend(chunk_markdown(path.read_text(encoding="utf-8"), path.name))

        # Rebuild from scratch so removed KB content doesn't linger.
        if client.search_index in set(index_client.list_index_names()):
            index_client.delete_index(client.search_index)
        index_client.create_index(build_index(client.search_index))
        SearchClient(endpoint, client.search_index, credential).upload_documents(docs)
        print(f"{client.client_id}: uploaded {len(docs)} chunks to '{client.search_index}'")


if __name__ == "__main__":
    main(sys.argv[1:])
