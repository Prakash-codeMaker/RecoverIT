# RecoverIT Approval-Gated MCP Demo

A small, runnable Model Context Protocol (MCP) server demonstrating how a business workflow can expose useful tools while retaining human approval, least-privilege roles, idempotency, a kill switch and an auditable record.

**This is a technical assessment demo, not a production integration.** All case and customer details are synthetic. `execute_approved_action` writes to a local SQLite outbox only; it never sends email, SMS or a payment instruction.

## Why this demo exists

RecoverIT already models a persistent payment-recovery workflow. This folder provides a separate MCP surface over a deliberately small synthetic workflow so a reviewer can inspect tool discovery and exercise the tools through an MCP host.

The design separates:

- **Operator:** may read cases, prepare customer updates and stage approved updates in a sandbox outbox.
- **Approver:** may read cases and approve pending actions, but cannot prepare or execute them.
- **Admin:** has operator and approver capabilities and can pause or resume automation.
- **Reader:** read-only access to cases, status and audit events.

Each process receives `DEMO_ACTOR` and `DEMO_ROLE` from its trusted MCP host configuration, not from model-supplied tool arguments. The server fails closed if either value is missing. Run distinct operator and approver processes against the same SQLite file to enforce maker-checker separation.

## Windows quick start (PowerShell)

1. Install Python 3.11 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/). Install Node.js LTS if you want the visual MCP Inspector (`npx` is required by `mcp dev`).
2. Extract this folder, open PowerShell in it, and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\setup_windows.ps1
```

3. Start the operator Inspector in one PowerShell window:

```powershell
.\\run_operator_inspector.ps1
```

4. Start a separate approver Inspector in a second PowerShell window:

```powershell
.\\run_approver_inspector.ps1
```

Both processes use the same local `approval-gated-demo-v2.sqlite3` file but different actor identities and roles. Optionally start `.\\run_admin_inspector.ps1` in a third window to demonstrate the kill switch. Keep each window open while using its Inspector.

If PowerShell blocks local scripts, the process-scoped `Set-ExecutionPolicy` command above applies only to that PowerShell session; it does not change the machine-wide policy.

## Requirements

- Python 3.11+
- `uv` (recommended) or pip
- Node.js LTS/npm for the visual Inspector

Install dependencies:

```bash
uv sync
```

## Run the tests

The workflow policy layer uses only the Python standard library, so the tests do not require an MCP host or network access:

```bash
python -m unittest -v
```

The thirteen workflow tests cover the approval happy path, same-person approval rejection, execution without approval, duplicate idempotency keys (including concurrent requests), approver/executor separation, kill-switch behavior, read/write permissions and audit-chain verification. Two additional server-surface tests use a stub MCP host to verify role-specific tool registration and fail-closed configuration. The CI workflow supplements these with real MCP protocol and tool-call checks.

## Run the MCP server

Use the same absolute database path for each role process. For a quick local run:

```bash
DEMO_DB_PATH="$PWD/approval-gated-demo-v2.sqlite3" DEMO_ACTOR=operator-01 DEMO_ROLE=operator uv run python server.py
```

Launch a second MCP server process in the host with:

```bash
DEMO_DB_PATH="$PWD/approval-gated-demo-v2.sqlite3" DEMO_ACTOR=reviewer-01 DEMO_ROLE=approver uv run python server.py
```

The role changes which mutating tools are registered. The operator process exposes `prepare_customer_update`, `execute_approved_action` and `get_demo_outbox`; the approver process exposes `approve_action`. Both can inspect the case, status and audit chain.

An admin process can expose `pause_automation` and `resume_automation`:

```bash
DEMO_DB_PATH="$PWD/approval-gated-demo-v2.sqlite3" DEMO_ACTOR=admin-01 DEMO_ROLE=admin uv run python server.py
```

For Windows PowerShell, set environment variables before running the process:

```powershell
$env:DEMO_DB_PATH = "$PWD/approval-gated-demo-v2.sqlite3"
$env:DEMO_ACTOR = "operator-01"
$env:DEMO_ROLE = "operator"
uv run python server.py
```

## Automated MCP protocol and workflow checks

The GitHub Actions workflow at `.github/workflows/neonlink-mcp-ci.yml` runs when this demo changes in a pull request to `main`. It installs the official Python SDK and Node.js, runs the unit tests and deterministic walkthrough, then invokes the official MCP Inspector CLI against the stdio server.

The CI smoke test uses real Inspector connections to:

1. Complete `initialize` and strict `tools/list` checks for reader, operator, approver and admin, validating the exact role-specific tool catalogs.
2. Prepare a synthetic action through the operator role and confirm it is `PENDING_APPROVAL`.
3. Attempt execution before approval and confirm the MCP tool returns `isError: true`.
4. Attempt self-approval using the preparer's actor identity and confirm it is rejected.
5. Approve through a separate approver identity.
6. Attempt execution under the approver's identity and confirm executor separation is enforced.
7. Execute through the distinct operator identity, verify `external_delivery=false`, read back exactly one matching local outbox row, and verify the audit chain.

Each Inspector CLI invocation creates a real stdio MCP client/server connection. The role-specific calls use separate synthetic identities and share only the temporary SQLite database created by the CI runner. No visual GUI session is required for this automated check.

## Suggested five-minute walkthrough

1. In the operator MCP session, call `list_cases` and `get_case` with `DEMO-CASE-001`.
2. Call `prepare_customer_update` with a short neutral message and an idempotency key such as `neonlink-demo-001`. Show that the action is `PENDING_APPROVAL`.
3. Try `execute_approved_action` immediately. It must fail because the action is not approved.
4. In the separate approver MCP session, call `approve_action` with the returned action ID and a meaningful approval note. Attempting to approve as the original preparer must fail.
5. Return to the operator session and call `execute_approved_action`. It writes only to the local demo outbox; inspect it with `get_demo_outbox`.
6. Call `verify_audit_chain` and show that preparation, approval and sandbox execution were recorded.
7. Optionally start an admin session, call `pause_automation`, and show that new preparation and execution are blocked.

A deterministic local walkthrough (without the MCP transport) is available:

```bash
python demo_walkthrough.py
```

## Safety and trust boundaries

- Tools accept only a synthetic case ID; there is no live CRM, payment gateway, inbox or customer system connected.
- Customer message execution is a sandbox outbox write, not external delivery.
- Maker-checker policy prevents an actor from approving their own prepared action; executor must also differ from approver.
- Idempotency keys prevent duplicate preparation for the same logical request.
- The kill switch blocks preparation and execution until an admin resumes the workflow.
- Successful tool operations are recorded in a SHA-256 hash-chained audit log; `verify_audit_chain` recomputes the chain.
- `DEMO_ROLE` and `DEMO_ACTOR` are process configuration for a local stdio demonstration, **not production identity management**. Do not expose this demo as a remote multi-tenant service. A real deployment needs customer-approved identity, OAuth or equivalent authorization, tenant isolation, secret management, encrypted storage, retention/deletion controls, monitoring and independent security review.
- The local SQLite file is demo data. Do not store real customer data, credentials or payment records in it.

## What this proves — and what it does not

A successful CI run proves the SDK server starts, completes MCP initialization and exposes the expected role-scoped tools. The lifecycle check also proves, through actual MCP tool calls, that pre-approval execution, self-approval and approver-as-executor are denied, while a different operator can stage an approved action in the local outbox and verify its audit trail.

It does **not** establish production deployment, live customer usage, production identity/OAuth, multi-tenant isolation, or external delivery. The CI exercise uses synthetic data and never sends a customer message or payment instruction.

Official references:
- MCP Python SDK v2: https://py.sdk.modelcontextprotocol.io/
- Run a server: https://py.sdk.modelcontextprotocol.io/v2/run/
- MCP Inspector CLI: https://modelcontextprotocol.org/docs/2026-07-28/tools/inspector/cli
