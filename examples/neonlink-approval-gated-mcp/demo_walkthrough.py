"""Run a deterministic, synthetic walkthrough of the approval-gated workflow."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from workflow import WorkflowStore


def show(label, value):
    print(f"\n=== {label} ===")
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str))


with TemporaryDirectory() as tmp:
    store = WorkflowStore(Path(tmp) / "walkthrough.sqlite3")
    show("1. Operator reads case", store.get_case("DEMO-CASE-001", "operator-01", "operator"))
    prepared = store.prepare_customer_update(
        "DEMO-CASE-001",
        "We are reviewing your payment and will share an update shortly.",
        "walkthrough-idempotency-001",
        "operator-01",
        "operator",
    )
    action_id = prepared["action"]["action_id"]
    show("2. Action prepared (not sent)", prepared)

    try:
        store.execute_approved_action(action_id, "operator-01", "operator")
    except Exception as exc:
        show("3. Execution blocked before approval", {"blocked": True, "reason": str(exc)})

    show(
        "4. Separate approver approves",
        store.approve_action(action_id, "I reviewed the proposed wording.", "reviewer-01", "approver"),
    )
    show("5. Operator executes to local sandbox outbox", store.execute_approved_action(action_id, "operator-01", "operator"))
    show("6. Sandbox outbox", store.get_outbox("operator-01", "operator"))
    show("7. Audit chain verification", store.verify_audit_chain("reader-01", "reader"))
