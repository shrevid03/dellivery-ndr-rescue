"""SQLite for local work and tests, Postgres when DATABASE_URL points at one."""
import os
import sqlite3
import threading
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, api_key TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS shipments (
  id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, awb TEXT NOT NULL, ndr_id TEXT NOT NULL, brand TEXT,
  reason TEXT, remark TEXT, attempt_no INTEGER, attempted_at TEXT, name TEXT, phone TEXT, phone_hash TEXT,
  lang TEXT, line1 TEXT, landmark TEXT, city TEXT, pincode TEXT, cod_amount DOUBLE PRECISION, item TEXT,
  tms_status TEXT, seen_at DOUBLE PRECISION NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS ship_ndr ON shipments (tenant_id, ndr_id);
CREATE INDEX IF NOT EXISTS ship_awb ON shipments (tenant_id, awb);
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, shipment_id TEXT NOT NULL UNIQUE, token TEXT NOT NULL UNIQUE,
  source TEXT NOT NULL, lang TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL, outcome TEXT,
  handoff_reason TEXT, state TEXT NOT NULL, started_at DOUBLE PRECISION NOT NULL,
  first_reply_at DOUBLE PRECISION, resolved_at DOUBLE PRECISION, last_out_at DOUBLE PRECISION,
  last_in_at DOUBLE PRECISION, reminded_at DOUBLE PRECISION, updated_at DOUBLE PRECISION NOT NULL,
  llm_calls INTEGER NOT NULL DEFAULT 0, llm_in INTEGER NOT NULL DEFAULT 0, llm_out INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS conv_status ON conversations (status, updated_at);
CREATE TABLE IF NOT EXISTS messages (
  id __SERIAL__, conversation_id TEXT NOT NULL, sender TEXT NOT NULL, text TEXT NOT NULL,
  created_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS msg_conv ON messages (conversation_id, id);
CREATE TABLE IF NOT EXISTS events (
  id __SERIAL__, tenant_id TEXT NOT NULL, shipment_id TEXT NOT NULL, conversation_id TEXT, kind TEXT NOT NULL,
  detail TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS ev_ship ON events (shipment_id, id);
CREATE TABLE IF NOT EXISTS writes (
  id __SERIAL__, tenant_id TEXT NOT NULL, shipment_id TEXT NOT NULL, conversation_id TEXT, action TEXT NOT NULL,
  payload TEXT NOT NULL, idem_key TEXT NOT NULL UNIQUE, status TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0,
  error TEXT, created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_live_write ON writes (shipment_id, action) WHERE status IN ('pending', 'done');
CREATE TABLE IF NOT EXISTS optouts (
  tenant_id TEXT NOT NULL, phone_hash TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL,
  PRIMARY KEY (tenant_id, phone_hash));
"""


class DB:
    def __init__(self, url: str):
        self.pg = url.startswith(("postgres://", "postgresql://"))
        if self.pg:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
            self.pool = ConnectionPool(url, min_size=1, max_size=8, open=True,
                                       kwargs={"row_factory": dict_row, "autocommit": True},
                                       check=ConnectionPool.check_connection)
        else:
            path = url.replace("sqlite:///", "", 1) or ":memory:"
            if os.path.dirname(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
            self.lite = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self.lite.row_factory = sqlite3.Row
            self.lite.execute("PRAGMA journal_mode=WAL")
            self.lock = threading.RLock()
        serial = "BIGSERIAL PRIMARY KEY" if self.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        for stmt in SCHEMA.replace("__SERIAL__", serial).split(";\n"):
            if stmt.strip():
                self.run(stmt)

    @contextmanager
    def _cursor(self):
        if self.pg:
            with self.pool.connection() as conn, conn.cursor() as cur:
                yield cur
        else:
            with self.lock:
                cur = self.lite.cursor()
                try:
                    yield cur
                finally:
                    cur.close()

    def run(self, sql: str, params: tuple = ()) -> int:
        with self._cursor() as cur:
            cur.execute(sql.replace("?", "%s") if self.pg else sql, params or (None if self.pg else ()))
            return cur.rowcount

    def all(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._cursor() as cur:
            cur.execute(sql.replace("?", "%s") if self.pg else sql, params or (None if self.pg else ()))
            return [dict(r) for r in cur.fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def insert(self, table: str, row: dict, ignore=False) -> int:
        cols = ", ".join(row)
        marks = ", ".join("?" * len(row))
        tail = " ON CONFLICT DO NOTHING" if ignore else ""
        return self.run(f"INSERT INTO {table} ({cols}) VALUES ({marks}){tail}", tuple(row.values()))

    def update(self, table: str, row_id, **fields) -> None:
        sets = ", ".join(f"{k} = ?" for k in fields)
        self.run(f"UPDATE {table} SET {sets} WHERE id = ?", (*fields.values(), row_id))
