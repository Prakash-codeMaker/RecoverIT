# Neon Link / RecoverIT MCP Demo — Verification Report

**Verification date:** 1 January 2027 (GitHub-hosted CI)  
**Scope:** MCP assessment demo in RecoverIT pull request #2, branch `neonlink-approval-gated-mcp-demo`.

## Executive status

The demo has passed a real MCP Inspector CLI protocol and tool-call workflow on a GitHub-hosted Ubuntu runner. The workflow installed the official MCP Python SDK (`mcp==2.4.1`), completed MCP `initialize` and strict `tools/list` checks for all four roles (reader, operator, approver and admin), then exercised the approval-gated workflow through actual MCP stdio tool calls and separate synthetic identities.

The latest full lifecycle run completed successfully:
- **15/15 unit tests passed** (13 workflow-policy tests and 2 server-surface tests).
- Python compilation passed.
- The deterministic synthetic workflow walkthrough passed.
- Inspector initialize and strict tool discovery passed for all four roles.
- The live Inspector lifecycle passed preparation, policy-denial cases, approval by a distinct actor, sandbox execution, outbox readback and audit verification.

**What has actually been verified:** SDK installation, stdio MCP initialization, role-specific tool discovery, actual MCP tool calls, maker-checker denial, approver/executor separation, sandbox-only outbox staging and audit-chain verification.

**What has not been verified:** A graphical Inspector GUI session, production identity/OAuth, multi-tenant isolation, production deployment, external customer delivery, live provider integration or paying-merchant usage. The CI exercise uses synthetic data only and never sends a customer message or payment instruction.

## Verified GitHub Actions run

- Full lifecycle run: https://github.com/Prakash-codeMaker/RecoverIT/actions/runs/53144209660 — **success**.
- Pull request: https://github.com/Prakash-codeMaker/RecoverIT/pull/2 — open, not merged.

The final successful job log reports MCP protocol version `2025-11-25` and server name `recoverit-approval-gated-demo` for each role. The test is performed using the official MCP Inspector CLI as a real stdio client.

## Real MCP lifecycle results

The CI sequence uses separate Inspector CLI invocations, each starting a fresh stdio MCP client/server connection. The operator and approver processes share only the temporary SQLite database created by the runner.

| Step | Result | Evidence |
|---|---|---|
| Reader / operator / approver / admin `initialize` and strict `tools/list` | Passed | Exact expected tool catalog surfaced for all four roles |
| Operator prepares a synthetic customer update | Passed | Action entered `PENDING_APPROVAL` |
| Operator attempts execution before approval | Rejected | MCP tool returned `isError: true`; Inspector exit code 5 |
| Preparer attempts to approve using the same actor identity | Rejected | MCP tool returned `isError: true` |
| Separate approver approves the action | Passed | Action state changed to `APPROVED`; approver recorded as `ci-approver` |
| Approver identity attempts to execute its own approval | Rejected | MCP tool returned `isError: true` |
| Distinct operator executes the approved action | Passed | State `EXECUTED`; `external_delivery=false`; local outbox ID returned |
| Operator reads local outbox | Passed | Exactly one matching row returned with the expected synthetic message |
| Operator verifies audit chain | Passed | Audit hash chain valid across four events |

The CI output explicitly reported:
- `PASS operator prepared synthetic action ACT-0D8FF10C11D6 as PENDING_APPROVAL.`
- `PASS maker-checker blocked approval by the original preparer identity with MCP isError=true.`
- `PASS separate approver approved the action.`
- `PASS executor separation blocked the approver from executing their own approval with MCP isError=true.`
- `PASS operator staged action ACT-0D8FF10C11D6 to local outbox OUT-1978878658D9; external_delivery=false.`
- `PASS operator read back exactly one matching local sandbox outbox row.`
- `PASS audit chain valid across 4 events.`

The IDs above are synthetic CI-run values, not customer or payment identifiers.

## Role tool-discovery matrix

| Role | Tool discovery result |
|---|---|
| Reader | Read-only tools: list/get case, workflow status, audit log and audit-chain verification |
| Operator | Reader tools plus prepare update, execute approved action and inspect sandbox outbox |
| Approver | Reader tools plus approve action |
| Admin | Reader tools plus operator and approver actions, pause and resume automation |

The discovery test uses Inspector's strict schema check, so role catalogs are validated against the expected tool names rather than merely checking that a server started.

## CI verification matrix

| Check | Result | What it establishes |
|---|---:|---|
| Official MCP SDK installation | Passed; `mcp==2.4.1` | SDK dependency resolves and installs on the hosted runner |
| MCP Inspector initialize handshake | Passed for all 4 roles | Each real stdio server initializes through Inspector |
| Strict MCP `tools/list` | Passed for all 4 roles | Exact role-specific catalog is exposed |
| Actual Inspector tool calls | Passed | Reads and state transitions use the MCP protocol, not direct in-process method calls |
| Negative approval / execution checks | 3/3 rejected as expected | Unapproved execution, self-approval and approver-as-executor fail closed |
| Positive approval path | Passed | Distinct approver can approve, distinct operator can execute |
| Local outbox readback | Passed | Exactly one matching synthetic entry; no external delivery |
| Audit-chain verification | Passed | Four recorded workflow events verify |
| Workflow policy tests | 13/13 passed | Approval separation, idempotency, concurrency, kill switch, outbox and audit behavior |
| Server-surface tests | 2/2 passed | Role-specific registration and fail-closed configuration |
| Overall test suite | 15/15 passed | Deterministic workflow logic and registration tests pass |
| Python compilation | Passed | Python sources compile |
| Synthetic walkthrough | Passed | Local approval-gated workflow and audit verification complete |
| Audit tampering | Detected | Modifying an event causes chain verification to fail |
| Concurrent idempotency | Passed | 100 concurrent submissions across 20 workers with one case/key produced one action and one outbox row |
| External side effects | None | No customer message, payment, or provider integration was triggered |

## What this demonstrates for an agent-engineering role

The portfolio evidence is intentionally split into three parts:

1. **RecoverIT:** an independent product build for persistent, evidence-aware payment issue resolution. AI interprets reports and documents; deterministic application logic governs case state, eligibility, approvals, retries, duplicate protection and resolution. Its provider connections include Razorpay test-mode integration. This is not a live paying-merchant deployment.
2. **GHOSTCAP Core:** an alpha evaluator for tool-using agent runs. It evaluates captured calls, results, preconditions, model-visible observations and resulting state against explicit task contracts. Synthetic fixtures do not prove real-agent accuracy or production coverage.
3. **MCP assessment demo:** a deliberately small, synthetic MCP-facing tool surface showing role-scoped tools, a separate approver, maker-checker restrictions, idempotency, a kill switch and sandbox-only execution.

The intended message is **reliable, controlled tool use**, not simply that an LLM can call a function.

## Architecture and trust boundaries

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

The admin role can pause or resume automation. Database and actor/role settings are local demo configuration. They are not a production identity system, OAuth implementation or multi-tenant permission boundary. A real deployment needs customer-approved identity, authorization, tenant isolation, secrets management, encrypted storage, retention/deletion controls, monitoring, backups and independent security review.

## Improvements synchronized to GitHub PR #2

- Replaced the older simple workflow store with the richer `WorkflowStore` implementation.
- Added explicit SQLite connection lifecycle management.
- Added status, case, audit-log and outbox read tools.
- Enforced fail-closed role/actor configuration.
- Added 13 workflow-policy tests and 2 server-surface tests.
- Scoped idempotency keys to each case and reject reuse with a changed request payload.
- Added an additive request-fingerprint migration and a fresh Windows database filename to avoid stale pre-release DB schemas.
- Added Windows setup, test, walkthrough and separate operator/approver/admin Inspector scripts.
- Added GitHub Actions CI to install the SDK, run tests and compile the package.
- Added real MCP Inspector protocol, strict role catalog and approval-gated lifecycle checks.
- Kept all example data synthetic and all execution sandbox-only.

## Remaining work before treating it as a production/client deployment reference

1. Record a short screen demonstration of the role separation and local sandbox outbox using a visual MCP host.
2. For any real client project, replace environment-trusted demo roles with client-approved identity/OAuth and authorization; add tenant isolation, secrets management, retention controls, monitoring, backups and security review.
3. Keep the current scope clear: all demo records are synthetic and no external messages or payments are sent.

## Employment / application status

- Application submitted to Neon Link; confirmation received with résumé and voice introduction on 1 January 2027.
- Follow-up sent confirming approximately 20 hours/week, proposed rate of INR 450/hour and asking about a paid pilot / earliest 4 January 2027 start.
- A separate note shared the MCP demonstration pull request and earlier protocol/tool-discovery evidence.
- **No interview, offer, assessment invitation, client assignment or start date is confirmed.** The proposed start date is a request, not a promise.

## References

- Official MCP Python SDK v2: https://py.sdk.modelcontextprotocol.io/
- Run a server over stdio or Streamable HTTP: https://py.sdk.modelcontextprotocol.io/v2/run/
- Official MCP Inspector CLI documentation: https://modelcontextprotocol.org/docs/2026-07-28/tools/inspector/cli
- Official MCP Python SDK repository: https://github.com/modelcontextprotocol/python-sdk
- RecoverIT GitHub PR #2: https://github.com/Prakash-codeMaker/RecoverIT/pull/2
