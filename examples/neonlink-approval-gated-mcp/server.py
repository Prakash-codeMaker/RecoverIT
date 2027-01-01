"""Local MCP facade for a synthetic, approval-gated payment workflow.

Run separate operator and approver processes with the same DEMO_DB_PATH.
DEMO_ACTOR and DEMO_ROLE come from trusted MCP host configuration, not tool arguments.
"""
import os
from pathlib import Path
from mcp.server import MCPServer
from workflow import Store

ROLE = os.getenv("DEMO_ROLE", "operator").lower().strip()
ACTOR = os.getenv("DEMO_ACTOR", "operator-01").strip()
DB = os.getenv("DEMO_DB_PATH", str(Path.home() / ".recoverit-mcp-demo" / "demo.sqlite3"))
if ROLE not in {"reader", "operator", "approver", "admin"} or not ACTOR:
    raise RuntimeError("Set DEMO_ROLE to reader/operator/approver/admin and DEMO_ACTOR to a non-empty ID.")

store = Store(DB)
mcp = MCPServer(
    "recoverit-approval-gated-demo",
    instructions="Synthetic-only demo. No external systems are connected. Executed messages go to a local outbox only."
)

@mcp.tool()
def list_cases() -> list[dict]:
    """List the synthetic payment cases available to this process role."""
    return store.list_cases(ACTOR, ROLE)

@mcp.tool()
def verify_audit_chain() -> dict:
    """Recompute the SHA-256 audit chain and report whether it verifies."""
    return store.verify(ACTOR, ROLE)

if ROLE in {"operator", "admin"}:
    @mcp.tool()
    def prepare_customer_update(case_id: str, message: str, idempotency_key: str) -> dict:
        """Prepare a customer update; this does not send anything."""
        return store.prepare(case_id, message, idempotency_key, ACTOR, ROLE)

    @mcp.tool()
    def execute_approved_action(action_id: str) -> dict:
        """Stage an approved update in the local sandbox outbox; never sends externally."""
        return store.execute(action_id, ACTOR, ROLE)

    @mcp.tool()
    def get_demo_outbox() -> list[dict]:
        """Read the local sandbox outbox."""
        return store.outbox(ACTOR, ROLE)

if ROLE in {"approver", "admin"}:
    @mcp.tool()
    def approve_action(action_id: str, approval_note: str) -> dict:
        """Approve a pending action. The approver cannot be its preparer."""
        return store.approve(action_id, approval_note, ACTOR, ROLE)

if ROLE == "admin":
    @mcp.tool()
    def pause_automation(reason: str) -> dict:
        """Activate the kill switch; new preparation and execution are blocked."""
        return store.pause(True, reason, ACTOR, ROLE)

    @mcp.tool()
    def resume_automation(reason: str) -> dict:
        """Resume automation after an administrator records a reason."""
        return store.pause(False, reason, ACTOR, ROLE)

if __name__ == "__main__":
    mcp.run()
