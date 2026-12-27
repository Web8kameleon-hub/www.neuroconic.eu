from __future__ import annotations

import os
import sqlite3

from neurosonic_auth import NeurosonicAuth


def test_dev_shell_mirrors_register_and_entitlement_to_sqlite(tmp_path, monkeypatch):
    monkeypatch.setenv("NEUROSONIC_DEV_SHELL", "1")
    monkeypatch.delenv("LONGO_URL", raising=False)
    db_path = tmp_path / "dev.db"
    monkeypatch.setenv("NEUROSONIC_DEV_DB", str(db_path))

    auth = NeurosonicAuth(root_dir=str(tmp_path / "auth"))
    result = auth.register("devshell@example.com", "password123")

    assert result["email"] == "devshell@example.com"
    assert result["token"]

    auth.set_entitlement(
        "devshell@example.com", {"tier": "unlimited", "expires_at": 9_999_999_999}
    )

    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT email, user_id FROM users").fetchall()
    conn.close()
    assert rows == [("devshell@example.com", result["user_id"])]

    status = auth.dev_shell_status()
    assert status["enabled"] is True
    assert status["backend"] == "sqlite"
    assert status["users"] == 1


def test_dev_shell_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("NEUROSONIC_DEV_SHELL", raising=False)
    monkeypatch.delenv("LONGO_URL", raising=False)

    auth = NeurosonicAuth(root_dir=str(tmp_path / "auth"))
    assert auth.dev_shell_status() == {"enabled": False, "backend": "json"}
    assert not (tmp_path / "dev.db").exists()


def test_dev_shell_records_stripe_receipts(tmp_path, monkeypatch):
    monkeypatch.setenv("NEUROSONIC_DEV_SHELL", "1")
    monkeypatch.delenv("LONGO_URL", raising=False)
    monkeypatch.setenv("NEUROSONIC_DEV_DB", str(tmp_path / "dev.db"))

    auth = NeurosonicAuth(root_dir=str(tmp_path / "auth"))
    assert auth._dev_store is not None
    receipt_id = auth._dev_store.record_receipt(
        "buyer@example.com", "checkout.session.completed", {"amount_total": 100}
    )
    assert receipt_id >= 1
    receipts = auth._dev_store.receipts("buyer@example.com")
    assert receipts and receipts[0]["event_type"] == "checkout.session.completed"
    assert receipts[0]["payload"]["amount_total"] == 100
