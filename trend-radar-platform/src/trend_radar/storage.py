from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .models import AgentRun, ClusterResult, DocumentRecord, SignalRecord


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS signals (
                    id TEXT PRIMARY KEY, document_id TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cluster_runs (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS api_catalog (
                    key TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
                """
            )

    def put_document(self, item: DocumentRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO documents VALUES (?, ?, ?)",
                (item.id, item.model_dump_json(), item.collected_at.isoformat()),
            )

    def put_signal(self, item: SignalRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO signals VALUES (?, ?, ?, ?)",
                (item.id, item.document_id, item.model_dump_json(), item.created_at.isoformat()),
            )

    def put_cluster(self, item: ClusterResult) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO cluster_runs VALUES (?, ?, ?)",
                (item.id, item.model_dump_json(), item.created_at.isoformat()),
            )

    def put_agent_run(self, item: AgentRun) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO agent_runs VALUES (?, ?, ?)",
                (item.id, item.model_dump_json(), item.started_at.isoformat()),
            )

    def list_documents(self, limit: int = 500) -> list[DocumentRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM documents ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [DocumentRecord.model_validate_json(row[0]) for row in rows]

    def get_document(self, item_id: str) -> DocumentRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM documents WHERE id=?", (item_id,)).fetchone()
        return DocumentRecord.model_validate_json(row[0]) if row else None

    def list_signals(self, limit: int = 2000) -> list[SignalRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM signals ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [SignalRecord.model_validate_json(row[0]) for row in rows]

    def latest_cluster(self, mode: str | None = None) -> ClusterResult | None:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM cluster_runs ORDER BY created_at DESC LIMIT 50").fetchall()
        for row in rows:
            item = ClusterResult.model_validate_json(row[0])
            if mode is None or item.mode == mode:
                return item
        return None

    def list_agent_runs(self, limit: int = 100) -> list[AgentRun]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM agent_runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [AgentRun.model_validate_json(row[0]) for row in rows]

    def put_catalog(self, entries: list[dict]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM api_catalog")
            conn.executemany(
                "INSERT INTO api_catalog VALUES (?, ?)",
                [(f"{item.get('category')}::{item.get('name')}::{i}", json.dumps(item)) for i, item in enumerate(entries)],
            )

    def list_catalog(self, category: str | None = None, limit: int = 500) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM api_catalog LIMIT ?", (limit * 4,)).fetchall()
        data = [json.loads(row[0]) for row in rows]
        if category:
            data = [item for item in data if item.get("category", "").lower() == category.lower()]
        return data[:limit]
