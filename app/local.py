"""On-prem backends: search and storage in local SQLite files.

Used when the client's data must stay on their own server. Same interfaces as
the Azure versions (Retriever, RecordStore), so the agent doesn't change.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from app.chunking import chunk_markdown
from app.config import ClientConfig, clients_dir_path
from app.search import Passage
from app.store import make_record

_WORD_RE = re.compile(r"\w+")


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path, check_same_thread=False)


class SQLiteRetriever:
    """Keyword search (SQLite FTS5, BM25 ranking). One virtual table holds every
    index; each row is tagged with its index name so clients never mix."""

    def __init__(self, path: Path):
        self._db = _connect(Path(path))
        self._db.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5("
            "index_name UNINDEXED, source UNINDEXED, title, content, tokenize='porter')"
        )

    def replace_index(self, index: str, chunks: list[dict]) -> None:
        with self._db:
            self._db.execute("DELETE FROM passages WHERE index_name = ?", (index,))
            self._db.executemany(
                "INSERT INTO passages (index_name, source, title, content) VALUES (?, ?, ?, ?)",
                [(index, c["source"], c["title"], c["content"]) for c in chunks],
            )

    def search(self, index: str, query: str, top: int = 3) -> list[Passage]:
        # Quote each word so user text can't use FTS syntax (or break it).
        words = _WORD_RE.findall(query.lower())
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words)
        rows = self._db.execute(
            "SELECT source, title, content FROM passages "
            "WHERE passages MATCH ? AND index_name = ? ORDER BY bm25(passages) LIMIT ?",
            (match, index, top),
        ).fetchall()
        return [Passage(*row) for row in rows]


def index_clients(retriever: SQLiteRetriever, clients: dict[str, ClientConfig],
                  clients_dir: Path | None = None) -> None:
    """Rebuild each client's local index from its kb/ folder."""
    base = clients_dir_path(clients_dir)
    for client in clients.values():
        chunks: list[dict] = []
        for path in sorted((base / client.client_id / "kb").glob("*.md")):
            chunks.extend(chunk_markdown(path.read_text(encoding="utf-8"), path.name))
        retriever.replace_index(client.search_index, chunks)


class SQLiteStore:
    """Records in a local SQLite file instead of Cosmos DB."""

    def __init__(self, path: Path):
        self._db = _connect(Path(path))
        with self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, client_id TEXT, "
                "type TEXT, data TEXT, conversation_id TEXT, created_at TEXT)"
            )

    def save(self, client_id, record_type, data, conversation_id):
        record = make_record(client_id, record_type, data, conversation_id)
        with self._db:
            self._db.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?, ?, ?)",
                (record["id"], client_id, record_type, json.dumps(data), conversation_id,
                 record["created_at"]),
            )
        return record

    def list(self, client_id, limit=50):
        rows = self._db.execute(
            "SELECT id, client_id, type, data, conversation_id, created_at FROM records "
            "WHERE client_id = ? ORDER BY created_at DESC LIMIT ?",
            (client_id, limit),
        ).fetchall()
        keys = ("id", "client_id", "type", "data", "conversation_id", "created_at")
        return [{**dict(zip(keys, row)), "data": json.loads(row[3])} for row in rows]
