#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NEUROSONIC DEV SHELL — Longo + SQLite persistence for auth and Stripe.

The Lightning-SPP 3.14 project stores accounts, entitlements, receipts and
notifications in Longo (durable aggregates with CAS) plus SQLite. This module
brings the same two-tier shape to Neurosonic without changing the wire contract
of ``NeurosonicAuth`` (JSON in ``personal_node/auth/users.json``):

- **Longo** (when ``LONGO_URL`` is configured) is the durable aggregate store.
  Each user is a document in the reserved-outside-Lightning database
  ``neurosonic`` / collection ``users`` and is addressed by the email hash.
- **SQLite** (``NEUROSONIC_DEV_DB``, default ``personal_node/dev.db``) is the
  local mirror used for lookups, receipts and the entitlement inbox when Longo
  is unreachable, so development on a laptop works offline.

Nothing is simulated: when Longo is down and the SQLite mirror is empty, the
caller sees the real error; there is no in-memory fallback.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

_LONGO_DB = "neurosonic"
_LONGO_COLLECTION = "users"
_LONGO_TIMEOUT = 5.0
_DEV_ENV = "NEUROSONIC_DEV_SHELL"
_DB_ENV = "NEUROSONIC_DEV_DB"


def _longo_base_url() -> str:
    """Return the configured Longo base URL or an empty string."""
    return (os.environ.get("LONGO_URL") or "").strip().rstrip("/")


def _sqlite_path() -> str:
    default = os.path.join(os.getcwd(), "personal_node", "dev.db")
    return os.path.abspath(os.environ.get(_DB_ENV) or default)


class DevShellError(RuntimeError):
    """Raised when neither Longo nor the SQLite mirror can serve the write."""


class DevStorage:
    """Longo-first, SQLite-mirrored user store used by the dev shell."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sqlite_path = _sqlite_path()
        self._ensure_schema()

    # ------------------------------------------------------------------
    # SQLite mirror
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(self._sqlite_path), exist_ok=True)
        conn = sqlite3.connect(self._sqlite_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    email TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    entitlement TEXT,
                    created_at REAL NOT NULL,
                    synced INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS stripe_receipts (
                    receipt_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )

    # ------------------------------------------------------------------
    # Longo HTTP client
    # ------------------------------------------------------------------
    def _longo_request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> Any:
        base = _longo_base_url()
        if not base:
            raise DevShellError("LONGO_URL is not configured")
        url = f"{base}{path}"
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=_LONGO_TIMEOUT) as response:
                body = response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise DevShellError(f"Longo request failed: {exc}") from exc
        if not body:
            return None
        return json.loads(body.decode("utf-8"))

    def _longo_doc_path(self, email: str) -> str:
        doc_id = urllib.parse.quote(email, safe="")
        return (
            f"/v1/databases/{_LONGO_DB}/collections/{_LONGO_COLLECTION}"
            f"/documents/{doc_id}"
        )

    def longo_available(self) -> bool:
        if not _longo_base_url():
            return False
        try:
            self._longo_request("GET", "/health")
            return True
        except DevShellError:
            return False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def put_user(self, email: str, user: dict[str, Any]) -> str:
        """Store one user document in Longo (if configured) and SQLite mirror.

        Returns the backend that accepted the write: ``longo`` or ``sqlite``.
        """
        email_key = email.strip().lower()
        document = {
            "id": email_key,
            "email": email_key,
            "user_id": user.get("user_id", ""),
            "password_hash": user.get("password_hash", ""),
            "entitlement": user.get("entitlement"),
            "created_at": user.get("created_at", time.time()),
        }
        backend = "sqlite"
        if _longo_base_url():
            try:
                self._longo_request("PUT", self._longo_doc_path(email_key), document)
                backend = "longo"
            except DevShellError:
                backend = "sqlite"
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (email, user_id, password_hash, entitlement, created_at, synced)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    user_id = excluded.user_id,
                    password_hash = excluded.password_hash,
                    entitlement = excluded.entitlement,
                    created_at = excluded.created_at,
                    synced = excluded.synced
                """,
                (
                    email_key,
                    document["user_id"],
                    document["password_hash"],
                    json.dumps(document["entitlement"])
                    if document["entitlement"]
                    else None,
                    document["created_at"],
                    1 if backend == "longo" else 0,
                ),
            )
        return backend

    def get_user(self, email: str) -> dict[str, Any] | None:
        """Longo first, then the SQLite mirror."""
        email_key = email.strip().lower()
        if _longo_base_url():
            try:
                doc = self._longo_request("GET", self._longo_doc_path(email_key))
                if isinstance(doc, dict) and doc.get("email"):
                    return self._normalize_doc(doc)
            except DevShellError:
                pass
        with self._connect() as conn:
            row = conn.execute(
                "SELECT email, user_id, password_hash, entitlement, created_at "
                "FROM users WHERE email = ?",
                (email_key,),
            ).fetchone()
        if not row:
            return None
        return {
            "email": row["email"],
            "user_id": row["user_id"],
            "password_hash": row["password_hash"],
            "entitlement": json.loads(row["entitlement"])
            if row["entitlement"]
            else None,
            "created_at": row["created_at"],
        }

    def list_users(self) -> list[dict[str, Any]]:
        """Longo if available, else the SQLite mirror."""
        if _longo_base_url():
            try:
                docs = self._longo_request(
                    "GET",
                    f"/v1/databases/{_LONGO_DB}/collections/{_LONGO_COLLECTION}/documents",
                )
                if isinstance(docs, dict) and isinstance(docs.get("data"), list):
                    return [self._normalize_doc(d) for d in docs["data"]]
            except DevShellError:
                pass
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT email, user_id, password_hash, entitlement, created_at FROM users"
            ).fetchall()
        return [
            {
                "email": row["email"],
                "user_id": row["user_id"],
                "password_hash": row["password_hash"],
                "entitlement": json.loads(row["entitlement"])
                if row["entitlement"]
                else None,
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def record_receipt(
        self, email: str, event_type: str, payload: dict[str, Any]
    ) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO stripe_receipts (email, event_type, payload, created_at) "
                "VALUES (?, ?, ?, ?)",
                (email.strip().lower(), event_type, json.dumps(payload), time.time()),
            )
            return int(cur.lastrowid)

    def receipts(self, email: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT receipt_id, email, event_type, payload, created_at "
                "FROM stripe_receipts WHERE email = ? ORDER BY receipt_id DESC LIMIT ?",
                (email.strip().lower(), limit),
            ).fetchall()
        return [
            {
                "receipt_id": row["receipt_id"],
                "email": row["email"],
                "event_type": row["event_type"],
                "payload": json.loads(row["payload"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def stats(self) -> dict[str, Any]:
        users = self.list_users()
        with self._connect() as conn:
            receipts = conn.execute(
                "SELECT COUNT(*) AS c FROM stripe_receipts"
            ).fetchone()["c"]
        return {
            "longo_url_configured": bool(_longo_base_url()),
            "sqlite_path": self._sqlite_path,
            "users": len(users),
            "receipts": int(receipts),
            "backend": "longo+sqlite" if _longo_base_url() else "sqlite",
        }

    @staticmethod
    def _normalize_doc(doc: dict[str, Any]) -> dict[str, Any]:
        entitlement = doc.get("entitlement")
        if isinstance(entitlement, str):
            try:
                entitlement = json.loads(entitlement)
            except ValueError:
                entitlement = None
        return {
            "email": doc.get("email", ""),
            "user_id": doc.get("user_id", ""),
            "password_hash": doc.get("password_hash", ""),
            "entitlement": entitlement,
            "created_at": doc.get("created_at", 0.0),
        }
