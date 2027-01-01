# RecoverIT Approval-Gated MCP Demo

A runnable Python MCP server illustrating a business workflow with role-scoped tools, human approval, idempotency, a kill switch and a verifiable audit trail.

**Assessment demo only.** All records are synthetic. There is no live CRM, inbox, payment gateway or customer connection. Executing an action writes to a local SQLite outbox; it never sends a message.

## Roles

- Reader: list synthetic cases and verify the audit chain.
- Operator: list cases, prepare updates and stage approved updates into the sandbox outbox.
- Approver: list cases and approve pending updates; cannot prepare or execute them.
- Admin: operator and approver capabilities plus pause/resume controls.

Run different server processes with the same database file and different DEMO_ACTOR / DEMO_ROLE values. Tool exposure is restricted when the server starts. Actor and role are process configuration, not model-supplied arguments.

## Setup

Python 3.11+ is required. The implementation uses the official MCP Python SDK v2.

~~~bash
uv sync
python -m unittest discover -v
~~~

## Launch

Operator process:

~~~bash
DEMO_DB_PATH="$PWD/demo.sqlite3" DEMO_ACTOR=operator-01 DEMO_ROLE=operator uv run python server.py
~~~

Approver process (in a second MCP host entry):

~~~bash
DEMO_DB_PATH="$PWD/demo.sqlite3" DEMO_ACTOR=reviewer-01 DEMO_ROLE=approver uv run python server.py
~~~

Admin process:

~~~bash
DEMO_DB_PATH="$PWD/demo.sqlite3" DEMO_ACTOR=admin-01 DEMO_ROLE=admin uv run python server.py
~~~

The official MCP Inspector can be used to inspect and call the tools. The MCP SDK v2 server uses stdio by default.

## Five-minute demo

1. In the operator session, call list_cases.
2. Call prepare_customer_update with case ID DEMO-CASE-001, a short neutral message and an idempotency key. The action is PENDING_APPROVAL.
3. Try execute_approved_action before approval. It must fail.
4. In the approver session, call approve_action with the action ID and a review note.
5. Return to the operator session and call execute_approved_action. It stages the message in the local outbox only.
6. Call get_demo_outbox and verify_audit_chain.
7. Optionally use the admin process to pause automation and show that new preparation/execution is blocked.

## Guardrails demonstrated

- Tool visibility is role-scoped at server startup.
- The preparer cannot approve their own action; the executor must differ from the approver.
- Idempotency keys stop duplicate action preparation.
- A global kill switch blocks preparation and execution.
- Successful state-changing operations are recorded in a SHA-256 hash chain.
- Executed updates are placed in a sandbox outbox; external delivery is explicitly disabled.

## Limitations — do not treat this as production-ready

This is a local stdio demonstration. DEMO_ROLE and DEMO_ACTOR are trusted process configuration, not an OAuth identity system or multi-tenant authorization boundary. Do not expose this demo remotely or put real customer data in it. A real client deployment needs client-approved identity/OAuth, tenant isolation, secret management, encryption, retention/deletion controls, monitoring, backups and an independent security review. The synthetic test case and demo do not prove live customer use or production outcomes.

The MCP server API follows the official Python SDK documentation: https://py.sdk.modelcontextprotocol.io/
