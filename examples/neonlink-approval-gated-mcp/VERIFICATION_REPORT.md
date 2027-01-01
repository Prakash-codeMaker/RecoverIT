# Neon Link / RecoverIT MCP Demo — Internal Verification Report

**Verification date:** 1 January 2027 (18:21 IST re-run)  
**Scope:** Local assessment package and GitHub pull request #2.

## Executive status

The deterministic workflow implementation passes **15 local tests**: 13 workflow-policy tests and 2 server-registration-surface tests. The synthetic end-to-end walkthrough completes, Python compilation passes, concurrent duplicate preparation is verified, and the audit-chain test detects deliberate tampering.

The **actual MCP protocol launch remains unverified in this environment**. Python 3.13.5 and Node.js/npm's `npx` are present, but the official MCP Python SDK is not installed. An attempt to run `uv sync` failed because this environment could not resolve `pypi.org` (DNS/network unavailable). The current official SDK v2 documentation shows the `MCPServer`, `@mcp.tool()` and `mcp.run()` API used in `server.py`; this is API-source verification, not a successful live protocol handshake.

## What we are trying to prove

Neon Link is hiring engineers to build agents that perform useful multi-step business work through tools and integrations, while keeping permissions scoped, consequential actions human-approved, actions auditable, failures recoverable and reliability measurable.

The portfolio evidence is intentionally split into three parts:

1. **RecoverIT:** an independent product build for persistent, evidence-aware payment issue resolution. AI interprets reports and documents; deterministic application logic governs case state, eligibility, approvals, retries, duplicate protection and resolution. Its provider connections include Razorpay test-mode integration. This is not a live paying-merchant deployment.
2. **GHOSTCAP Core:** an alpha evaluator for tool-using agent runs. It evaluates captured calls, results, preconditions, model-visible observations and resulting state against explicit task contracts. Synthetic fixtures do not prove real-agent accuracy or production coverage.
3. **MCP assessment demo:** a deliberately small, synthetic MCP-facing tool surface showing role-scoped tools, a separate approver, maker-checker restrictions, idempotency, a kill switch and sandbox-only execution.

The intended message is **reliable, controlled tool use**, not simply that an LLM can call a function.

## Internal test results

| Check | Result | What it establishes |
|---|---:|---|
| Workflow policy tests | 13/13 passed | Approval separation, denied unapproved execution, idempotency scope and payload matching, concurrent duplicate requests, kill switch, resume, outbox and audit behavior |
| Server-surface tests | 2/2 passed | Role-specific tool registration and fail-closed missing-role configuration, using a stub MCP host |
| Overall local test suite | 15/15 passed | Deterministic workflow logic and registration conditions pass |
| Python compilation | Passed | Python files compile syntactically |
| Synthetic walkthrough | Passed | Operator prepares → approval blocks execution → separate approver approves → operator stages to local outbox → audit verifies |
| Audit tampering | Detected | Modifying an existing audit event makes verification fail |
| Concurrent idempotency | Passed | 100 concurrent submissions across 20 workers with one case/key produced one action and one outbox row |
| Actual MCP SDK installation | Blocked | Package-index DNS/network unavailable in this environment |
| MCP Inspector / real protocol handshake | Not run | Requires installing the official SDK/CLI and using Node.js/npx on a networked machine |
| Windows scripts | Not executed here | They require PowerShell on a Windows machine |

## Architecture and control flow

```text
Business request
      |
      v
Operator MCP tools -----> prepare action (PENDING_APPROVAL)
                                  |
                                  v
                         Separate approver role
                                  |
                         explicit approval note
                                  |
                                  v
Operator executes approved action
                                  |
                                  v
                        Local SQLite outbox
                        (no external delivery)
                                  |
                                  v
                          Hash-chained audit
```

The admin role can pause or resume automation. Database and actor/role settings are local demo configuration. They are not a production identity system, OAuth implementation or multi-tenant permission boundary.

## Improvements synchronized to GitHub PR #2

- Replaced the older simple workflow store with the richer `WorkflowStore` implementation used by the internal test package.
- Added explicit SQLite connection lifecycle management.
- Added status, case, audit-log and outbox read tools.
- Enforced fail-closed role/actor configuration.
- Added 13 workflow-policy tests and 2 server-surface tests.
- Scoped idempotency keys to each case and reject reuse with a changed request payload.
- Added an additive request-fingerprint migration and a fresh Windows database filename to avoid stale pre-release DB schemas.
- Added Windows setup, test, walkthrough and separate operator/approver/admin Inspector scripts.
- Updated the README and project configuration to match the local package.
- Kept all example data synthetic and all execution sandbox-only.

## Additional edge-case verification

Idempotency keys are scoped to a case. Reusing the same key with the same case and identical request returns the original action; reusing it with a changed message is rejected; using the same key on a different case creates a separate action. A stress test ran 100 concurrent submissions across 20 workers and produced one action, one sandbox outbox entry and a valid audit chain.

## Gaps before calling this interview-ready

1. On a networked Windows machine, run `setup_windows.ps1` with Python 3.11+, uv and Node.js LTS installed.
2. Confirm the actual MCP CLI starts the server and opens MCP Inspector.
3. Connect separate operator and approver sessions to the same absolute SQLite database path; call the tools in the documented order.
4. Confirm the discovered tools match the role matrix and no external message is sent.
5. Record a short screen demo only after the actual Inspector run succeeds.
6. For any real client project, replace environment-trusted demo roles with client-approved identity/OAuth and authorization; add tenant isolation, secrets management, retention controls, monitoring, backups and security review.

## Employment / application status

- Application submitted to Neon Link; confirmation received with résumé and voice introduction on 1 January 2027.
- Follow-up sent confirming approximately 20 hours/week, proposed rate of INR 450/hour and asking about a paid pilot / earliest 4 January 2027 start.
- A separate note shared the MCP demonstration pull request.
- **No interview, offer, assessment invitation, client assignment or start date is confirmed.** The proposed start date is a request, not a promise.

## References

- Official MCP Python SDK v2: https://py.sdk.modelcontextprotocol.io/
- Run a server over stdio or Streamable HTTP: https://py.sdk.modelcontextprotocol.io/v2/run/
- Official SDK repository: https://github.com/modelcontextprotocol/python-sdk
- RecoverIT GitHub PR #2: https://github.com/Prakash-codeMaker/RecoverIT/pull/2
