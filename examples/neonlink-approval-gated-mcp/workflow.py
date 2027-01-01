from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


class PolicyError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pack(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class Store:
    def __init__(self, path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        with self.db() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cases(
              case_id TEXT PRIMARY KEY, merchant TEXT NOT NULL, payment_ref TEXT NOT NULL,
              amount_minor INTEGER NOT NULL, currency TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS actions(
              action_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, message TEXT NOT NULL,
              state TEXT NOT NULL, idem_key TEXT NOT NULL UNIQUE, prepared_by TEXT NOT NULL,
              approved_by TEXT, approval_note TEXT, executed_by TEXT);
            CREATE TABLE IF NOT EXISTS outbox(
              action_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, destination TEXT NOT NULL,
              message TEXT NOT NULL, staged_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS audit(
              seq INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL,
              actor TEXT NOT NULL, role TEXT NOT NULL, event TEXT NOT NULL,
              target TEXT NOT NULL, details TEXT NOT NULL, previous_hash TEXT NOT NULL,
              event_hash TEXT NOT NULL);
            """)
            c.execute("INSERT OR IGNORE INTO meta VALUES('paused','false')")
            c.execute(
              "INSERT OR IGNORE INTO cases VALUES(?,?,?,?,?,?)",
              ("DEMO-CASE-001","Harbor Outfitters (synthetic)","PAY-DEMO-8472",12900,"USD","ACTIVE")
            )

    def db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        return c

    @staticmethod
    def allow(role, roles):
        if role not in roles:
            raise PolicyError("This process role is not permitted to perform that operation.")

    def audit(self, c, actor, role, event, target, details):
        last = c.execute("SELECT event_hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        previous = last["event_hash"] if last else "GENESIS"
        body = {"timestamp":now(),"actor":actor,"role":role,"event":event,
                "target":target,"details":details,"previous_hash":previous}
        digest = hashlib.sha256(pack(body).encode()).hexdigest()
        c.execute("INSERT INTO audit(timestamp,actor,role,event,target,details,previous_hash,event_hash) VALUES(?,?,?,?,?,?,?,?)",
                  (body["timestamp"],actor,role,event,target,pack(details),previous,digest))

    def list_cases(self, actor, role):
        self.allow(role, {"reader","operator","approver","admin"})
        with self.db() as c:
            rows = c.execute("SELECT * FROM cases").fetchall()
            self.audit(c,actor,role,"CASES_LISTED","cases",{"count":len(rows)})
            return [dict(r) for r in rows]

    def prepare(self, case_id, message, key, actor, role):
        self.allow(role, {"operator","admin"})
        message, key = message.strip(), key.strip()
        if not message or len(message) > 1200 or not key or len(key) > 120:
            raise PolicyError("Provide a message (1-1200 chars) and idempotency key (1-120 chars).")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old = c.execute("SELECT * FROM actions WHERE idem_key=?", (key,)).fetchone()
            if old:
                return {"duplicate":True,"action":dict(old)}
            paused = c.execute("SELECT value FROM meta WHERE key='paused'").fetchone()["value"] == "true"
            if paused:
                raise PolicyError("Kill switch is active.")
            case = c.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
            if not case or case["status"] != "ACTIVE":
                raise PolicyError("Case not found or not active.")
            action_id = "ACT-" + uuid.uuid4().hex[:12].upper()
            c.execute("INSERT INTO actions VALUES(?,?,?,?,?,?,?,?,?)",
                      (action_id,case_id,message,"PENDING_APPROVAL",key,actor,None,None,None))
            self.audit(c,actor,role,"ACTION_PREPARED",action_id,{"case_id":case_id,"idempotency_key":key})
            row = c.execute("SELECT * FROM actions WHERE action_id=?", (action_id,)).fetchone()
            return {"duplicate":False,"action":dict(row)}

    def approve(self, action_id, note, actor, role):
        self.allow(role, {"approver","admin"})
        note = note.strip()
        if not note or len(note) > 500:
            raise PolicyError("Approval note must contain 1-500 characters.")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM actions WHERE action_id=?", (action_id,)).fetchone()
            if not row or row["state"] != "PENDING_APPROVAL":
                raise PolicyError("Action not found or not awaiting approval.")
            if row["prepared_by"] == actor:
                raise PolicyError("Maker-checker: preparer cannot approve their own action.")
            c.execute("UPDATE actions SET state='APPROVED',approved_by=?,approval_note=? WHERE action_id=?",
                      (actor,note,action_id))
            self.audit(c,actor,role,"ACTION_APPROVED",action_id,{"note":note})
            return dict(c.execute("SELECT * FROM actions WHERE action_id=?", (action_id,)).fetchone())

    def execute(self, action_id, actor, role):
        self.allow(role, {"operator","admin"})
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            paused = c.execute("SELECT value FROM meta WHERE key='paused'").fetchone()["value"] == "true"
            if paused:
                raise PolicyError("Kill switch is active; execution blocked.")
            row = c.execute("SELECT * FROM actions WHERE action_id=?", (action_id,)).fetchone()
            if not row or row["state"] != "APPROVED":
                raise PolicyError("Only approved actions can be executed.")
            if row["approved_by"] == actor:
                raise PolicyError("Executor must differ from approver.")
            c.execute("INSERT INTO outbox VALUES(?,?,?,?,?)",
                      (action_id,row["case_id"],"buyer@example.invalid",row["message"],now()))
            c.execute("UPDATE actions SET state='EXECUTED',executed_by=? WHERE action_id=?", (actor,action_id))
            self.audit(c,actor,role,"ACTION_STAGED_TO_SANDBOX_OUTBOX",action_id,{"external_delivery":False})
            return {"action_id":action_id,"state":"EXECUTED","external_delivery":False,
                    "note":"Written to local sandbox outbox; no message was sent."}

    def pause(self, paused, reason, actor, role):
        self.allow(role, {"admin"})
        if not reason.strip():
            raise PolicyError("A reason is required.")
        with self.db() as c:
            c.execute("UPDATE meta SET value=? WHERE key='paused'", ("true" if paused else "false",))
            self.audit(c,actor,role,"AUTOMATION_PAUSED" if paused else "AUTOMATION_RESUMED",
                       "automation",{"reason":reason})
            return {"paused":paused,"reason":reason}

    def outbox(self, actor, role):
        self.allow(role, {"operator","admin"})
        with self.db() as c:
            rows = c.execute("SELECT * FROM outbox ORDER BY staged_at DESC").fetchall()
            self.audit(c,actor,role,"OUTBOX_READ","outbox",{"count":len(rows)})
            return [dict(r) for r in rows]

    def verify(self, actor, role):
        self.allow(role, {"reader","operator","approver","admin"})
        with self.db() as c:
            rows = c.execute("SELECT * FROM audit ORDER BY seq").fetchall()
            prev = "GENESIS"
            for row in rows:
                body = {"timestamp":row["timestamp"],"actor":row["actor"],"role":row["role"],
                        "event":row["event"],"target":row["target"],
                        "details":json.loads(row["details"]),"previous_hash":prev}
                digest = hashlib.sha256(pack(body).encode()).hexdigest()
                if row["previous_hash"] != prev or row["event_hash"] != digest:
                    return {"valid":False,"failed_at_sequence":row["seq"]}
                prev = row["event_hash"]
            self.audit(c,actor,role,"AUDIT_CHAIN_VERIFIED","audit",{"checked_events":len(rows)})
            return {"valid":True,"checked_events":len(rows),"head_hash":prev}
