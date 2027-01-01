# Neon Link / RecoverIT MCP Demo — Verification Report

**Verification date:** 1 January 2027 (GitHub-hosted CI, 18:27 IST)  
**Scope:** MCP assessment demo in RecoverIT pull request #2, branch `neonlink-approval-gated-mcp-demo`.

## Executive status

The demo has now passed a real MCP Inspector CLI protocol/tool-discovery check on GitHub-hosted Ubuntu runners. The workflow installed the official MCP Python SDK (`mcp==2.4.1`), completed the MCP `initialize` handshake and strict `tools/list` requests for all four roles (reader, operator, approver and admin), and verified that each role exposes exactly the expected tool catalog.

Both the push and pull-request CI runs completed successfully. Each run also passed all **15 unit tests**, Python compilation and the deterministic synthetic workflow walkthrough. This is stronger than the previous stub-host-only verification.

**What has actually been verified:** SDK installation, stdio MCP initialization, server information, role-specific tool discovery, workflow policy tests and the local synthetic flow.

**What has not been verified:** A visual Inspector GUI session, a full live tool-call workflow across separate client sessions, production identity/OAuth, multi-tenant isolation, production deployment or any external customer delivery. No mutating tool was invoked by the CI Inspector test.

## Verified GitHub Actions runs

- Push run: https://github.com/Prakash-codeMaker/RecoverIT/actions/runs/53141567736 — **success**.
- Pull-request run: https://github.com/Prakash-codeMaker/RecoverIT/actions/runs/53141572437 — **success**.
- Pull request: https://github.com/Prakash-codeMaker/RecoverIT/pull/2 — open, not merged.

The real Inspector smoke test reported MCP protocol version `2025-11-25` and server name `recoverit-approval-gated-demo` for each role.

| Role | Tool discovery result |
|---|---|
| Reader | Read-only tools only: list/get case, workflow status, audit log and audit-chain verification |
| Operator | Reader tools plus prepare update, execute approved action and inspect sandbox outbox |
| Approver | Reader tools plus approve action |
| Admin | Reader tools plus operator and approver actions, pause and resume automation |

The smoke test used Inspector CLI with strict tool-list validation. It only performed `initialize` and `tools/list`; no write-capable business tool was called.

## CI verification matrix

| Check | Result | What it establishes |
|---|---:|---|
| Official MCP SDK installation | Passed; `mcp==2.4.1` | The SDK dependency resolves and installs on the hosted runner |
| MCP Inspector initialize handshake | Passed for all 4 roles | Each real stdio server initializes through Inspector |
| Strict MCP `tools/list` | Passed for all 4 roles | Reader/operator/approver/admin expose the exact intended catalog |
| Workflow policy tests | 13/13 passed | Approval separation, blocked unapproved execution, idempotency, concurrency, kill switch, outbox and audit behavior |
| Server-surface tests | 2/2 passed | Role-specific registration and fail-closed configuration |
| Overall test suite | 15/15 passed | Deterministic workflow logic and registration tests pass |
| Python compilation | Passed | Python sources compile |
| Synthetic walkthrough | Passed | Operator prepares → unapproved execution blocked → separate approver approves → operator stages to local outbox → audit verifies |
| Audit tampering | Detected | Modifying an event causes chain verification to fail |
| Concurrent idempotency | Passed | 100 concurrent submissions across 20 workers with one case/key produced one action and one outbox row |
| External side effects | None | CI only discovers tools; demo execution remains local sandbox outbox only |

## What we are trying to prove

Neon Link is hiring engineers to build agents that perform useful multi-step business work through tools and integrations, while keeping permissions scoped, consequential actions human-approved, actions auditable, failures recoverable and reliability measurable.

The portfolio evidence is intentionally split into three parts:

1. **RecoverIT:** an independent product build for persistent, evidence-aware payment issue resolution. AI interprets reports and documents; deterministic application logic governs case state, eligibility, approvals, retries, duplicate protection and resolution. Its provider connections include Razorpay test-mode integration. This is not a live paying-merchant deployment.
2. **GHOSTCAP Core:** an alpha evaluator for tool-using agent runs. It evaluates captured calls, results, preconditions, model-visible observations and resulting state against explicit task contracts. Synthetic fixtures do not prove real-agent accuracy or production coverage.
3. **MCP assessment demo:** a deliberately small, synthetic MCP-facing tool surface showing role-scoped tools, a separate approver, maker-checker restrictions, idempotency, a kill switch and sandbox-only execution.

The intended message is **reliable, controlled tool use**, not simply that an LLM can call a function.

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

- Replaced the older simple workflow store with the richer `WorkflowStore` implementation.
- Added explicit SQLite connection lifecycle management.
- Added status, case, audit-log and outbox read tools.
- Enforced fail-closed role/actor configuration.
- Added 13 workflow-policy tests and 2 server-surface tests.
- Scoped idempotency keys to each case and reject reuse with a changed request payload.
- Added an additive request-fingerprint migration and a fresh Windows database filename to avoid stale pre-release DB schemas.
- Added Windows setup, test, walkthrough and separate operator/approver/admin Inspector scripts.
- Added a GitHub Actions workflow that installs the SDK and runs tests plus the real Inspector protocol/tool-discovery smoke test.
- Added CI smoke test that uses Inspector CLI environment flags for distinct synthetic process roles.
- Updated the README and verification report to reflect the live CI evidence.
- Kept all example data synthetic and all execution sandbox-only.

## Additional edge-case verification

Idempotency keys are scoped to a case. Reusing the same key with the same case and identical request returns the original action; reusing it with a changed message is rejected; using the same key on a different case creates a separate action. A stress test ran 100 concurrent submissions across 20 workers and produced one action, one sandbox outbox entry and a valid audit chain.

## Remaining work before using this as a full client-project reference

1. Run the full operator → separate approver → operator execution flow through two real MCP client sessions, not just discovery.
2. Record a short screen demonstration of the role separation and the local sandbox outbox.
3. For any real client project, replace environment-trusted demo roles with client-approved identity/OAuth and authorization; add tenant isolation, secrets management, retention controls, monitoring, backups and security review.
4. Keep the current scope clear: all demo records are synthetic and no external messages or payments are sent.

## Employment / application status

- Application submitted to Neon Link; confirmation received with résumé and voice introduction on 1 January 2027.
- Follow-up sent confirming approximately 20 hours/week, proposed rate of INR 450/hour and asking about a paid pilot / earliest 4 January 2027 start.
- A separate note shared the MCP demonstration pull request.
- **No interview, offer, assessment invitation, client assignment or start date is confirmed.** The proposed start date is a request, not a promise.

## References

- Official MCP Python SDK v2: https://py.sdk.modelcontextprotocol.io/
- Run a server over stdio or Streamable HTTP: https://py.sdk.modelcontextprotocol.io/v2/run/
- Official MCP Inspector CLI documentation: https://modelcontextprotocol.org/docs/2026-07-28/tools/inspector/cli
- Official MCP Python SDK repository: https://github.com/modelcontextprotocol/python-sdk
- RecoverIT GitHub PR #2: https://github.com/Prakash-codeMaker/RecoverIT/pull/2
