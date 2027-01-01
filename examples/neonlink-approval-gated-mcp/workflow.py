"""Synthetic approval-gated workflow for the Neon Link technical demo.

This module contains no live provider integrations. Executed messages are
written only to a local SQLite outbox.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class PolicyError(ValueError):
    """Raised when a requested state transition violates policy."""


class NotFoundError(LookupError):
    """Raised when a case or action does not exist."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class WorkflowStore:
    """SQLite-backed demo state machine with a tamper-evident audit chain."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def _session(self):
        """Open a transaction and always close its SQLite connection."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _initialize(self) -> None:
        with self._session() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY,
                    merchant TEXT NOT NULL,
                    payment_reference TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('ACTIVE', 'PAUSED', 'RESOLVED')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS actions (
                    action_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES cases(case_id),
                    action_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('PENDING_APPROVAL', 'APPROVED', 'EXECUTED', 'REJECTED')),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    request_hash TEXT NOT NULL DEFAULT '',
                    prepared_by TEXT NOT NULL,
                    approved_by TEXT,
                    executed_by TEXT,
                    approval_note TEXT,
                    created_at TEXT NOT NULL,
                    approved_at TEXT,
                    executed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS outbox (
                    outbox_id TEXT PRIMARY KEY,
                    action_id TEXT NOT NULL UNIQUE REFERENCES actions(action_id),
                    case_id TEXT NOT NULL REFERENCES cases(case_id),
                    destination TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    role TEXT NOT NULL,
                    event TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_actions_case ON actions(case_id);
                CREATE INDEX IF NOT EXISTS idx_audit_seq ON audit_log(seq);
                """
            )
            # Additive migration for a demo DB created before request fingerprints.
            action_columns = {row["name"] for row in conn.execute("PRAGMA table_info(actions)")}
            if "request_hash" not in action_columns:
                conn.execute("ALTER TABLE actions ADD COLUMN request_hash TEXT NOT NULL DEFAULT ''")
            conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES('automation_paused', 'false')"
            )
            now = utc_now()
            conn.execute(
                """INSERT OR IGNORE INTO cases
                   (case_id, merchant, payment_reference, amount_minor, currency,
                    status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?)""",
                ("DEMO-CASE-001", "Harbor Outfitters (synthetic)", "PAY-DEMO-8472", 12900, "USD", now, now),
            )

    @staticmethod
    def _require(role: str, allowed: set[str]) -> None:
        if role not in allowed:
            raise PolicyError(f"Role '{role}' is not permitted for this operation.")

    def _audit(
        self,
        conn: sqlite3.Connection,
        actor: str,
        role: str,
        event: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any],
    ) -> None:
        previous = conn.execute(
            "SELECT event_hash FROM audit_log ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        previous_hash = previous["event_hash"] if previous else "GENESIS"
        body = {
            "timestamp": utc_now(),
            "actor": actor,
            "role": role,
            "event": event,
            "target_type": target_type,
            "target_id": target_id,
            "details": details,
            "previous_hash": previous_hash,
        }
        event_hash = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
        conn.execute(
            """INSERT INTO audit_log
               (event_id, timestamp, actor, role, event, target_type, target_id,
                details_json, previous_hash, event_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid.uuid4()), body["timestamp"], actor, role, event,
                target_type, target_id, canonical_json(details), previous_hash, event_hash,
            ),
        )

    def list_cases(self, actor: str, role: str) -> list[dict[str, Any]]:
        self._require(role, {"reader", "operator", "approver", "admin"})
        with self._session() as conn:
            rows = conn.execute(
                "SELECT * FROM cases ORDER BY created_at DESC"
            ).fetchall()
            self._audit(conn, actor, role, "CASES_LISTED", "collection", "cases", {"count": len(rows)})
            return [dict(row) for row in rows]

    def get_case(self, case_id: str, actor: str, role: str) -> dict[str, Any]:
        self._require(role, {"reader", "operator", "approver", "admin"})
        with self._session() as conn:
            row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Case '{case_id}' was not found.")
            self._audit(conn, actor, role, "CASE_READ", "case", case_id, {})
            return dict(row)

    def prepare_customer_update(
        self,
        case_id: str,
        message: str,
        idempotency_key: str,
        actor: str,
        role: str,
    ) -> dict[str, Any]:
        self._require(role, {"operator", "admin"})
        message = message.strip()
        idempotency_key = idempotency_key.strip()
        if not message or len(message) > 1200:
            raise PolicyError("Message must contain 1–1200 characters.")
        if not idempotency_key or len(idempotency_key) > 120:
            raise PolicyError("A 1–120 character idempotency key is required.")

        request_hash = hashlib.sha256(
            canonical_json({"case_id": case_id, "message": message}).encode("utf-8")
        ).hexdigest()
        scoped_idempotency_key = hashlib.sha256(
            canonical_json({"case_id": case_id, "key": idempotency_key}).encode("utf-8")
        ).hexdigest()

        with self._session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM actions WHERE idempotency_key = ?", (scoped_idempotency_key,)
            ).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise PolicyError(
                        "This idempotency key was already used for a different request on this case. "
                        "Use a new key for a changed message."
                    )
                return {"duplicate": True, "action": dict(existing)}

            paused = conn.execute(
                "SELECT value FROM meta WHERE key = 'automation_paused'"
            ).fetchone()["value"] == "true"
            if paused:
                raise PolicyError("Automation is paused; new actions cannot be prepared.")

            case = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
            if case is None:
                raise NotFoundError(f"Case '{case_id}' was not found.")
            if case["status"] != "ACTIVE":
                raise PolicyError("Only ACTIVE cases can receive a customer update.")

            action_id = f"ACT-{uuid.uuid4().hex[:12].upper()}"
            payload = {"destination": "buyer@example.invalid", "message": message}
            now = utc_now()
            conn.execute(
                """INSERT INTO actions
                   (action_id, case_id, action_type, payload_json, state, idempotency_key,
                    request_hash, prepared_by, created_at)
                   VALUES (?, ?, 'CUSTOMER_UPDATE', ?, 'PENDING_APPROVAL', ?, ?, ?, ?)""",
                (action_id, case_id, canonical_json(payload), scoped_idempotency_key,
                 request_hash, actor, now),
            )
            self._audit(
                conn, actor, role, "ACTION_PREPARED", "action", action_id,
                {"case_id": case_id, "action_type": "CUSTOMER_UPDATE", "idempotency_key": idempotency_key},
            )
            row = conn.execute("SELECT * FROM actions WHERE action_id = ?", (action_id,)).fetchone()
            return {"duplicate": False, "action": dict(row)}

    def approve_action(
        self,
        action_id: str,
        approval_note: str,
        actor: str,
        role: str,
    ) -> dict[str, Any]:
        self._require(role, {"approver", "admin"})
        note = approval_note.strip()
        if not note or len(note) > 500:
            raise PolicyError("An approval note of 1–500 characters is required.")
        with self._session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            action = conn.execute("SELECT * FROM actions WHERE action_id = ?", (action_id,)).fetchone()
            if action is None:
                raise NotFoundError(f"Action '{action_id}' was not found.")
            if action["state"] != "PENDING_APPROVAL":
                raise PolicyError(f"Action is '{action['state']}', not PENDING_APPROVAL.")
            if action["prepared_by"] == actor:
                raise PolicyError("Maker-checker policy: the preparer cannot approve their own action.")
            now = utc_now()
            conn.execute(
                "UPDATE actions SET state='APPROVED', approved_by=?, approval_note=?, approved_at=? WHERE action_id=?",
                (actor, note, now, action_id),
            )
            self._audit(conn, actor, role, "ACTION_APPROVED", "action", action_id, {"note": note})
            row = conn.execute("SELECT * FROM actions WHERE action_id = ?", (action_id,)).fetchone()
            return dict(row)

    def execute_approved_action(self, action_id: str, actor: str, role: str) -> dict[str, Any]:
        self._require(role, {"operator", "admin"})
        with self._session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            paused = conn.execute(
                "SELECT value FROM meta WHERE key = 'automation_paused'"
            ).fetchone()["value"] == "true"
            if paused:
                raise PolicyError("Kill switch is active; execution is blocked.")
            action = conn.execute("SELECT * FROM actions WHERE action_id = ?", (action_id,)).fetchone()
            if action is None:
                raise NotFoundError(f"Action '{action_id}' was not found.")
            if action["state"] != "APPROVED":
                raise PolicyError("Only APPROVED actions can be executed.")
            if not action["approved_by"] or action["approved_by"] == actor:
                raise PolicyError("Execution must be performed by someone other than the approver.")
            payload = json.loads(action["payload_json"])
            outbox_id = f"OUT-{uuid.uuid4().hex[:12].upper()}"
            now = utc_now()
            conn.execute(
                """INSERT INTO outbox(outbox_id, action_id, case_id, destination, message, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (outbox_id, action_id, action["case_id"], payload["destination"], payload["message"], now),
            )
            conn.execute(
                "UPDATE actions SET state='EXECUTED', executed_by=?, executed_at=? WHERE action_id=?",
                (actor, now, action_id),
            )
            self._audit(
                conn, actor, role, "ACTION_EXECUTED_TO_SANDBOX_OUTBOX", "action", action_id,
                {"outbox_id": outbox_id, "external_delivery": False},
            )
            return {
                "action_id": action_id,
                "state": "EXECUTED",
                "outbox_id": outbox_id,
                "external_delivery": False,
                "note": "Message staged in local demo outbox; no customer message was sent.",
            }

    def set_paused(self, paused: bool, reason: str, actor: str, role: str) -> dict[str, Any]:
        self._require(role, {"admin"})
        reason = reason.strip()
        if not reason or len(reason) > 500:
            raise PolicyError("A reason of 1–500 characters is required.")
        with self._session() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "UPDATE meta SET value = ? WHERE key = 'automation_paused'",
                ("true" if paused else "false",),
            )
            event = "AUTOMATION_PAUSED" if paused else "AUTOMATION_RESUMED"
            self._audit(conn, actor, role, event, "system", "automation", {"reason": reason})
            return {"automation_paused": paused, "reason": reason}

    def get_status(self, actor: str, role: str) -> dict[str, Any]:
        self._require(role, {"reader", "operator", "approver", "admin"})
        with self._session() as conn:
            paused = conn.execute(
                "SELECT value FROM meta WHERE key = 'automation_paused'"
            ).fetchone()["value"] == "true"
            counts = conn.execute(
                "SELECT state, COUNT(*) AS count FROM actions GROUP BY state"
            ).fetchall()
            self._audit(conn, actor, role, "WORKFLOW_STATUS_READ", "system", "workflow", {})
            return {
                "automation_paused": paused,
                "action_counts": {row["state"]: row["count"] for row in counts},
                "demo_mode": True,
            }

    def get_outbox(self, actor: str, role: str) -> list[dict[str, Any]]:
        self._require(role, {"operator", "admin"})
        with self._session() as conn:
            rows = conn.execute("SELECT * FROM outbox ORDER BY created_at DESC").fetchall()
            self._audit(conn, actor, role, "SANDBOX_OUTBOX_READ", "collection", "outbox", {"count": len(rows)})
            return [dict(row) for row in rows]

    def get_audit_log(self, limit: int, actor: str, role: str) -> list[dict[str, Any]]:
        self._require(role, {"reader", "operator", "approver", "admin"})
        if limit < 1 or limit > 100:
            raise PolicyError("Limit must be between 1 and 100.")
        with self._session() as conn:
            self._audit(conn, actor, role, "AUDIT_LOG_READ", "collection", "audit_log", {"limit": limit})
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY seq DESC LIMIT ?", (limit,)
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["details"] = json.loads(item.pop("details_json"))
                result.append(item)
            return result

    def verify_audit_chain(self, actor: str, role: str) -> dict[str, Any]:
        self._require(role, {"reader", "operator", "approver", "admin"})
        with self._session() as conn:
            rows = conn.execute("SELECT * FROM audit_log ORDER BY seq ASC").fetchall()
            previous = "GENESIS"
            for row in rows:
                body = {
                    "timestamp": row["timestamp"],
                    "actor": row["actor"],
                    "role": row["role"],
                    "event": row["event"],
                    "target_type": row["target_type"],
                    "target_id": row["target_id"],
                    "details": json.loads(row["details_json"]),
                    "previous_hash": previous,
                }
                expected = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
                if row["previous_hash"] != previous or row["event_hash"] != expected:
                    self._audit(conn, actor, role, "AUDIT_CHAIN_VERIFICATION_FAILED", "system", "audit_log", {"failed_at_sequence": row["seq"]})
                    return {"valid": False, "checked_events": row["seq"], "failed_at_sequence": row["seq"]}
                previous = row["event_hash"]
            checked = len(rows)
            self._audit(conn, actor, role, "AUDIT_CHAIN_VERIFIED", "system", "audit_log", {"checked_events": checked})
            return {"valid": True, "checked_events": checked, "head_hash": previous}
