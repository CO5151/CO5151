"""Tests for HumanTokenGate security mechanism."""

import time

import pytest

from src.core.exceptions import GateAuthorizationError
from src.security.token_gate import HumanTokenGate


def test_token_generation_and_valid_consumption(token_gate: HumanTokenGate):
    """Verify generating and consuming a valid token."""
    token = token_gate.generate_token(
        action_name="submit_portal_filing",
        payload_summary="Submitting work permit filing for 1 specialist",
    )
    assert token.startswith("CONFIRM-")

    # Verify consumption
    consumed = token_gate.verify_token(token, action_name="submit_portal_filing")
    assert consumed is True

    # One-time use: second attempt should fail
    with pytest.raises(GateAuthorizationError):
        token_gate.verify_token(token, action_name="submit_portal_filing")


def test_token_expiration(token_gate: HumanTokenGate):
    """Verify expired token is rejected."""
    token = token_gate.generate_token(
        action_name="submit_portal_filing",
        payload_summary="Submitting tax deferral dossier",
    )
    time.sleep(2.2)  # Exceed 2s TTL
    with pytest.raises(GateAuthorizationError):
        token_gate.verify_token(token, action_name="submit_portal_filing")


def test_token_action_mismatch(token_gate: HumanTokenGate):
    """Verify token issued for one action cannot be used for another."""
    token = token_gate.generate_token(
        action_name="export_dossier",
        payload_summary="Exporting local matrix",
    )
    with pytest.raises(GateAuthorizationError):
        token_gate.verify_token(token, action_name="submit_portal_filing")


def test_sqlite_backed_token_gate(temp_sqlite_db):
    """Verify token persistence across restarts using SQLite."""
    # Create gate with SQLite backend
    gate_1 = HumanTokenGate(token_expiry_seconds=10, sqlite_mgr=temp_sqlite_db)
    token = gate_1.generate_token(
        action_name="submit_portal_filing",
        payload_summary="Enterprise compliance filing",
    )

    # Simulate app restart / new instance
    gate_2 = HumanTokenGate(token_expiry_seconds=10, sqlite_mgr=temp_sqlite_db)
    assert gate_2.verify_token(token, action_name="submit_portal_filing") is True

    # Ensure it cannot be reused
    with pytest.raises(GateAuthorizationError):
        gate_2.verify_token(token, action_name="submit_portal_filing")


def test_token_bound_to_payload_hash(temp_sqlite_db):
    """A token approved for one payload cannot authorize a modified payload."""
    gate = HumanTokenGate(token_expiry_seconds=10, sqlite_mgr=temp_sqlite_db)
    token = gate.generate_token("email_send", "send dossier", payload_hash="hash-A")
    with pytest.raises(GateAuthorizationError):
        gate.verify_token(token, action_name="email_send", payload_hash="hash-B")
    assert gate.verify_token(token, action_name="email_send", payload_hash="hash-A") is True


def test_in_memory_token_bound_to_payload_hash(token_gate: HumanTokenGate):
    token = token_gate.generate_token("email_send", "send dossier", payload_hash="hash-A")
    with pytest.raises(GateAuthorizationError):
        token_gate.verify_token(token, action_name="email_send")


def test_pending_tokens_table_migrates_payload_hash(tmp_path):
    """Databases created before payload binding gain the column on startup."""
    import sqlite3

    from src.memory.sqlite_manager import SQLiteMemoryManager

    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE pending_tokens (token TEXT PRIMARY KEY, action_name TEXT NOT NULL, "
        "payload_summary TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL, "
        "is_consumed INTEGER DEFAULT 0)"
    )
    conn.commit()
    conn.close()

    gate = HumanTokenGate(token_expiry_seconds=10, sqlite_mgr=SQLiteMemoryManager(str(db)))
    token = gate.generate_token("email_send", "s", payload_hash="h")
    assert gate.verify_token(token, action_name="email_send", payload_hash="h") is True
