"""Where the agent saves what it collects (quotes, enquiries, handoffs)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Protocol


class RecordStore(Protocol):
    def save(self, client_id: str, record_type: str, data: dict, conversation_id: str) -> dict: ...

    def list(self, client_id: str, limit: int = 50) -> list[dict]: ...


def make_record(client_id: str, record_type: str, data: dict, conversation_id: str) -> dict:
    return {
        "id": uuid.uuid4().hex,
        "client_id": client_id,
        "type": record_type,
        "data": data,
        "conversation_id": conversation_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


class InMemoryStore:
    """For tests and local dev without Cosmos DB."""

    def __init__(self) -> None:
        self.records: list[dict] = []

    def save(self, client_id, record_type, data, conversation_id):
        record = make_record(client_id, record_type, data, conversation_id)
        self.records.append(record)
        return record

    def list(self, client_id, limit=50):
        matching = [r for r in self.records if r["client_id"] == client_id]
        return sorted(matching, key=lambda r: r["created_at"], reverse=True)[:limit]


class CosmosStore:
    """Azure Cosmos DB (NoSQL API). Partitioned by client_id so each client's
    data is kept together and queries stay cheap."""

    def __init__(self, endpoint: str, key: str, database: str = "receptionist",
                 container: str = "records"):
        from azure.cosmos import CosmosClient, PartitionKey

        db = CosmosClient(endpoint, credential=key).create_database_if_not_exists(database)
        self._container = db.create_container_if_not_exists(
            id=container, partition_key=PartitionKey(path="/client_id")
        )

    def save(self, client_id, record_type, data, conversation_id):
        record = make_record(client_id, record_type, data, conversation_id)
        self._container.create_item(record)
        return record

    def list(self, client_id, limit=50):
        items = self._container.query_items(
            query="SELECT TOP @limit * FROM c WHERE c.client_id = @cid ORDER BY c.created_at DESC",
            parameters=[{"name": "@limit", "value": limit}, {"name": "@cid", "value": client_id}],
            partition_key=client_id,
        )
        return [{k: v for k, v in item.items() if not k.startswith("_")} for item in items]
