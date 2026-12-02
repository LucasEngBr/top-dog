"""Memória persistente de clientes, mensagens, eventos e fila de aprovação (SQLite no MVP).

A interface é pequena de propósito para trocar por PostgreSQL sem tocar no orquestrador.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from ..models import CustomerState, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
  customer_id TEXT PRIMARY KEY, channel TEXT, state_json TEXT NOT NULL, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT, role TEXT, text TEXT, ts TEXT, meta_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_messages_customer ON messages(customer_id, id);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT, kind TEXT, payload_json TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT, draft TEXT, reason TEXT,
  status TEXT DEFAULT 'pending', final_text TEXT, ts TEXT
);
"""


class MemoryStore:
    def __init__(self, db_path: Path | str):
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)

    # -------------------------------------------------------------- estado
    def get_state(self, customer_id: str, channel: str = "whatsapp") -> CustomerState:
        row = self.conn.execute("SELECT state_json FROM customers WHERE customer_id=?", (customer_id,)).fetchone()
        if row:
            return CustomerState.model_validate_json(row["state_json"])
        return CustomerState(customer_id=customer_id, channel=channel)

    def save_state(self, state: CustomerState) -> None:
        state.updated_at = now()
        with self.lock:
            self.conn.execute(
                "INSERT INTO customers(customer_id, channel, state_json, updated_at) VALUES (?,?,?,?) "
                "ON CONFLICT(customer_id) DO UPDATE SET state_json=excluded.state_json, updated_at=excluded.updated_at",
                (state.customer_id, state.channel, state.model_dump_json(), state.updated_at.isoformat()),
            )
            self.conn.commit()

    # -------------------------------------------------------------- mensagens
    def add_message(self, customer_id: str, role: str, text: str, meta: dict | None = None) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO messages(customer_id, role, text, ts, meta_json) VALUES (?,?,?,?,?)",
                (customer_id, role, text, now().isoformat(), json.dumps(meta or {}, ensure_ascii=False, default=str)),
            )
            self.conn.commit()

    def history(self, customer_id: str, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT role, text FROM messages WHERE customer_id=? ORDER BY id DESC LIMIT ?", (customer_id, limit)
        ).fetchall()
        return [{"role": r["role"], "content": r["text"]} for r in reversed(rows)]

    # -------------------------------------------------------------- eventos (aprendizado / auditoria)
    def log_event(self, customer_id: str, kind: str, payload: Any) -> None:
        with self.lock:
            self.conn.execute(
                "INSERT INTO events(customer_id, kind, payload_json, ts) VALUES (?,?,?,?)",
                (customer_id, kind, json.dumps(payload, ensure_ascii=False, default=str), now().isoformat()),
            )
            self.conn.commit()

    def events(self, customer_id: str | None = None, kind: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM events WHERE 1=1", []
        if customer_id:
            q += " AND customer_id=?"; args.append(customer_id)
        if kind:
            q += " AND kind=?"; args.append(kind)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY id", args).fetchall()]

    # -------------------------------------------------------------- aprovação humana
    def queue_approval(self, customer_id: str, draft: str, reason: str) -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO approvals(customer_id, draft, reason, ts) VALUES (?,?,?,?)",
                (customer_id, draft, reason, now().isoformat()),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def pending_approvals(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM approvals WHERE status='pending' ORDER BY id")]

    def resolve_approval(self, approval_id: int, approved: bool, final_text: str | None = None) -> dict | None:
        row = self.conn.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
        if not row:
            return None
        status = "approved" if approved else "rejected"
        text = final_text or row["draft"]
        with self.lock:
            self.conn.execute("UPDATE approvals SET status=?, final_text=? WHERE id=?", (status, text, approval_id))
            self.conn.commit()
        return {**dict(row), "status": status, "final_text": text}
