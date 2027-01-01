"""Role-scoped MCP facade for the synthetic RecoverIT approval workflow.

Run one process per role. Each process shares DEMO_DB_PATH but receives its
actor and role from the trusted MCP host configuration, never model arguments.
"""
from __future__ import annotations

import os
from pathlib import Path

from mcp.server import MCPServer

from workflow import WorkflowStore

ROLE = os.getenv("DEMO_ROLE", "").strip().lower()
ACTOR = os.getenv("DEMO_ACTOR", "").strip()
DB_PATH = os.getenv("DEMO_DB_PATH", str(Path.home() / ".recoverit-mcp-demo" / "demo.sqlite3"))
ALLOWED_ROLES = {"reader", "operator", "approver", "admin"}
if ROLE not in ALLOWED_ROLES:
    raise RuntimeError(f"DEMO_ROLE must be explicitly set to one of {sorted(ALLOWED_ROLES)}")
if not ACTOR or len(ACTOR) > 80:
    raise RuntimeError("DEMO_ACTOR must be explicitly set to a non-empty identifier of at most 80 characters")

store = WorkflowStore(DB_PATH)
mcp = MCPServer(
    "recoverit-approval-gated-demo",
    instructions=(
        "Synthetic payment-support workflow demonstration. All records are fake. "
        "External delivery is disabled: execute_approved_action only writes to a local outbox. "
        "The process role is set by the MCP host environment, not by model-supplied arguments."
    ),
)


@mcp.tool()
def list_cases() -> list[dict]:
    """List synthetic payment cases visible to this process role."""
    return store.list_cases(ACTOR, ROLE)


@mcp.tool()
def get_case(case_id: str) -> dict:
    """Read one case by ID; this tool never changes case state."""
    return store.get_case(case_id, ACTOR, ROLE)


@mcp.tool()
def get_workflow_status() -> dict:
    """Return kill-switch state and counts of prepared, approved and executed actions."""
    return store.get_status(ACTOR, ROLE)


@mcp.tool()
def get_audit_log(limit: int = 20) -> list[dict]:
    """Read the hash-chained audit events (maximum 100)."""
    return store.get_audit_log(limit, ACTOR, ROLE)


@mcp.tool()
def verify_audit_chain() -> dict:
    """Recompute the audit hash chain and report whether all events verify."""
    return store.verify_audit_chain(ACTOR, ROLE)


if ROLE in {"operator", "admin"}:
    @mcp.tool()
    def prepare_customer_update(case_id: str, message: str, idempotency_key: str) -> dict:
        """Prepare a customer update. It is NOT sent until a different approver approves it."""
        return store.prepare_customer_update(case_id, message, idempotency_key, ACTOR, ROLE)

    @mcp.tool()
    def execute_approved_action(action_id: str) -> dict:
        """Stage an approved action in the local sandbox outbox; never sends externally."""
        return store.execute_approved_action(action_id, ACTOR, ROLE)

    @mcp.tool()
    def get_demo_outbox() -> list[dict]:
        """Inspect messages staged in the local demo outbox; no live delivery occurs."""
        return store.get_outbox(ACTOR, ROLE)


if ROLE in {"approver", "admin"}:
    @mcp.tool()
    def approve_action(action_id: str, approval_note: str) -> dict:
        """Approve a pending action. The approver must differ from its preparer."""
        return store.approve_action(action_id, approval_note, ACTOR, ROLE)


if ROLE == "admin":
    @mcp.tool()
    def pause_automation(reason: str) -> dict:
        """Activate the kill switch; no new action can be prepared or executed."""
        return store.set_paused(True, reason, ACTOR, ROLE)

    @mcp.tool()
    def resume_automation(reason: str) -> dict:
        """Deactivate the kill switch after an administrator records a reason."""
        return store.set_paused(False, reason, ACTOR, ROLE)


if __name__ == "__main__":
    mcp.run()
