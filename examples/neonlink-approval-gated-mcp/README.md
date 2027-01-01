# RecoverIT Approval-Gated MCP Demo

A small, runnable Model Context Protocol (MCP) server demonstrating how a business workflow can expose useful tools while retaining human approval, least-privilege roles, idempotency, a kill switch and an auditable record.

**This is a technical assessment demo, not a production integration.** All case and customer details are synthetic. \`execute_approved_action\` writes to a local SQLite outbox only; it never sends email, SMS or a payment instruction.

## Why this demo exists

RecoverIT already models a persistent payment-recovery workflow. This folder provides a separate MCP surface over a deliberately small synthetic workflow so a reviewer can inspect tool discovery and call the tools through an MCP host.

The design separates:

- **Operator:** may read cases, prepare customer updates and stage approved updates in a sandbox outbox.
- **Approver:** may read cases and approve pending actions, but cannot prepare or execute them.
- **Admin:** has operator and approver capabilities and can pause or resume automation.
- **Reader:** read-only access to cases, status and audit events.

Each process receives \`DEMO_ACTOR\` and \`DEMO_ROLE\` from its trusted MCP host configuration, not from model-supplied tool arguments. The server fails closed if either value is missing. Run distinct operator and approver processes against the same SQLite file to enforce maker-checker separation.

## Windows quick start (PowerShell)

1. Install Python 3.11 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/). Install Node.js LTS if you want the visual MCP Inspector (\`npx\` is required by \`mcp dev\`).
2. Extract this folder, open PowerShell in it, and run:

\`\`\`powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\setup_windows.ps1
\`\`\`

3. Start the operator Inspector in one PowerShell window:

\`\`\`powershell
.\\run_operator_inspector.ps1
\`\`\`

4. Start a separate approver Inspector in a second PowerShell window:

\`\`\`powershell
.\\run_approver_inspector.ps1
\`\`\`

Both processes use the same local \`demo.sqlite3\` file but different actor identities and roles. Optionally start \`.\\run_admin_inspector.ps1\` in a third window to demonstrate the kill switch. Keep each window open while using its Inspector.

If PowerShell blocks local scripts, the process-scoped \`Set-ExecutionPolicy\` command above applies only to that PowerShell session; it does not change the machine-wide policy.

## Requirements

- Python 3.11+
- \`uv\` (recommended) or pip
- Node.js LTS/npm for the visual Inspector

Install dependencies:

\`\`\`bash
uv sync
\`\`\`

## Run the tests

The workflow policy layer uses only the Python standard library, so the tests do not require an MCP host or network access:

\`\`\`bash
python -m unittest -v
\`\`\`

The eleven workflow tests cover the approval happy path, same-person approval rejection, execution without approval, duplicate idempotency keys (including concurrent requests), approver/executor separation, kill-switch behavior, read/write permissions and audit-chain verification. Two additional server-surface tests use a stub MCP host to verify role-specific tool registration and fail-closed configuration; they do not replace a real MCP protocol/Inspector test.

## Run the MCP server

Use the same absolute database path for each role process. For a quick local run:

\`\`\`bash
DEMO_DB_PATH="$PWD/demo.sqlite3" DEMO_ACTOR=operator-01 DEMO_ROLE=operator uv run python server.py
\`\`\`

Launch a second MCP server process in the host with:

\`\`\`bash
DEMO_DB_PATH="$PWD/demo.sqlite3" DEMO_ACTOR=reviewer-01 DEMO_ROLE=approver uv run python server.py
\`\`\`

The role changes which mutating tools are registered. The operator process exposes \`prepare_customer_update\`, \`execute_approved_action\` and \`get_demo_outbox\`; the approver process exposes \`approve_action\`. Both can inspect the case, status and audit chain.

An admin process can expose \`pause_automation\` and \`resume_automation\`:

\`\`\`bash
DEMO_DB_PATH="$PWD/demo.sqlite3" DEMO_ACTOR=admin-01 DEMO_ROLE=admin uv run python server.py
\`\`\`

For Windows PowerShell, set environment variables before running the process:

\`\`\`powershell
$env:DEMO_DB_PATH = "$PWD/demo.sqlite3"
$env:DEMO_ACTOR = "operator-01"
$env:DEMO_ROLE = "operator"
uv run python server.py
\`\`\`

## Suggested five-minute walkthrough

1. In the operator MCP session, call \`list_cases\` and \`get_case\` with \`DEMO-CASE-001\`.
2. Call \`prepare_customer_update\` with a short neutral message and an idempotency key such as \`neonlink-demo-001\`. Show that the action is \`PENDING_APPROVAL\`.
3. Try \`execute_approved_action\` immediately. It must fail because the action is not approved.
4. In the separate approver MCP session, call \`approve_action\` with the returned action ID and a meaningful approval note. Attempting to approve as the original preparer must fail.
5. Return to the operator session and call \`execute_approved_action\`. It writes only to the local demo outbox; inspect it with \`get_demo_outbox\`.
6. Call \`verify_audit_chain\` and show that preparation, approval and sandbox execution were recorded.
7. Optionally start an admin session, call \`pause_automation\`, and show that new preparation and execution are blocked.

A deterministic local walkthrough (without the MCP transport) is available:

\`\`\`bash
python demo_walkthrough.py
\`\`\`

## Safety and trust boundaries

- Tools accept only a synthetic case ID; there is no live CRM, payment gateway, inbox or customer system connected.
- Customer message execution is a sandbox outbox write, not external delivery.
- Maker-checker policy prevents an actor from approving their own prepared action; executor must also differ from approver.
- Idempotency keys prevent duplicate preparation for the same logical request.
- The kill switch blocks preparation and execution until an admin resumes the workflow.
- Successful tool operations are recorded in a SHA-256 hash-chained audit log; \`verify_audit_chain\` recomputes the chain.
- \`DEMO_ROLE\` and \`DEMO_ACTOR\` are process configuration for a local stdio demonstration, **not production identity management**. Do not expose this demo as a remote multi-tenant service. A real deployment needs customer-approved identity, OAuth or equivalent authorization, tenant isolation, secret management, encrypted storage, retention/deletion controls, monitoring and independent security review.
- The local SQLite file is demo data. Do not store real customer data, credentials or payment records in it.

## What this proves — and what it does not

It demonstrates an MCP server implementation using the official Python SDK v2 API, role-scoped tool registration, approval-gated workflow transitions, idempotency, a kill switch and auditable sandbox execution. It does **not** establish production deployment, live customer usage, MCP authentication for a multi-tenant service, or external delivery.

The deterministic workflow and registration tests are not substitutes for connecting a real MCP client/Inspector to the server. Complete that transport-level check on a networked machine after installing the SDK and Node.js.

Official references:
- MCP Python SDK v2: https://py.sdk.modelcontextprotocol.io/
- Run a server: https://py.sdk.modelcontextprotocol.io/v2/run/
