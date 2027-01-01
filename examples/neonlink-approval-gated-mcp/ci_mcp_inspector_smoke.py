"""Exercise real MCP initialization, role catalogs and an approval-gated lifecycle.

Each Inspector CLI invocation starts a fresh stdio server/client connection. The
operator, approver and negative identity checks use separate MCP connections
against one temporary SQLite file. All records are synthetic; execution is
confined to the local demo outbox.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

BASE_TOOLS = {
    "list_cases",
    "get_case",
    "get_workflow_status",
    "get_audit_log",
    "verify_audit_chain",
}
ROLE_TOOLS = {
    "reader": set(),
    "operator": {
        "prepare_customer_update",
        "execute_approved_action",
        "get_demo_outbox",
    },
    "approver": {"approve_action"},
    "admin": {
        "prepare_customer_update",
        "execute_approved_action",
        "get_demo_outbox",
        "approve_action",
        "pause_automation",
        "resume_automation",
    },
}


def inspector_request(
    role: str,
    actor: str,
    method: str,
    *,
    tool_name: str | None = None,
    tool_args: dict | None = None,
    expect_tool_error: bool = False,
) -> dict:
    db_path = os.environ["DEMO_DB_PATH"]
    command = [
        "npx",
        "--yes",
        "@modelcontextprotocol/inspector",
        "--cli",
        "uv",
        "run",
        "python",
        "server.py",
        "-e",
        f"DEMO_ROLE={role}",
        "-e",
        f"DEMO_ACTOR={actor}",
        "-e",
        f"DEMO_DB_PATH={db_path}",
        "--method",
        method,
    ]
    if method == "tools/list":
        command.append("--strict")
    if method == "tools/call":
        if not tool_name:
            raise ValueError("tool_name is required for tools/call")
        command.extend(["--tool-name", tool_name])
        if tool_args is not None:
            command.extend(["--tool-args-json", json.dumps(tool_args, separators=(",", ":"))])
    command.extend(["--format", "json"])

    completed = subprocess.run(
        command,
        cwd=Path(__file__).resolve().parent,
        env=os.environ.copy(),
        text=True,
        capture_output=True,
        timeout=240,
        check=False,
    )

    if expect_tool_error:
        if completed.returncode != 5:
            print(
                f"Expected Inspector tool-error exit 5 for {role}/{tool_name}; "
                f"got {completed.returncode}.\nstdout={completed.stdout}\nstderr={completed.stderr}",
                file=sys.stderr,
            )
            raise SystemExit(1)
    elif completed.returncode != 0:
        print(f"Inspector failed for role={role}, method={method}, tool={tool_name}.", file=sys.stderr)
        print(completed.stdout, file=sys.stderr)
        print(completed.stderr, file=sys.stderr)
        raise SystemExit(completed.returncode or 1)

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        print(f"Inspector returned invalid JSON for {role}/{method}: {exc}", file=sys.stderr)
        print(completed.stdout, file=sys.stderr)
        print(completed.stderr, file=sys.stderr)
        raise SystemExit(1) from exc

    if not isinstance(payload, dict):
        raise SystemExit(f"Unexpected Inspector result for {role}/{method}: {type(payload).__name__}")

    result = payload.get("result", payload)
    if expect_tool_error and result.get("isError") is not True:
        raise SystemExit(
            f"Expected isError=true from {role}/{tool_name}, got: {json.dumps(result, default=str)}"
        )
    if not expect_tool_error and method == "tools/call" and result.get("isError") is True:
        raise SystemExit(f"Unexpected MCP tool error from {role}/{tool_name}: {json.dumps(result, default=str)}")
    return result


def tool_value(result: dict):
    """Extract SDK structured content, falling back to JSON text content."""
    structured = result.get("structuredContent")
    if structured is not None:
        value = structured
        if isinstance(value, dict) and set(value) == {"result"}:
            value = value["result"]
        return value

    for block in result.get("content", []):
        if isinstance(block, dict) and isinstance(block.get("text"), str):
            raw = block["text"]
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return raw
    raise SystemExit(f"MCP tool returned no structured/text content: {json.dumps(result, default=str)}")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    db_path = Path(os.environ["DEMO_DB_PATH"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()

    # First prove all role identities complete real MCP initialize + strict discovery.
    for role, role_specific_tools in ROLE_TOOLS.items():
        actor = f"ci-{role}"
        initialized = inspector_request(role, actor, "initialize")
        protocol_version = initialized.get("protocolVersion")
        server_info = initialized.get("serverInfo")
        if not protocol_version or not isinstance(server_info, dict):
            raise SystemExit(
                f"MCP initialize response incomplete for {role}: {json.dumps(initialized, default=str)}"
            )

        listing = inspector_request(role, actor, "tools/list")
        tools = listing.get("tools")
        if not isinstance(tools, list):
            raise SystemExit(f"MCP tools/list returned no tool array for {role}: {json.dumps(listing, default=str)}")

        actual = {tool.get("name") for tool in tools if isinstance(tool, dict)}
        expected = BASE_TOOLS | role_specific_tools
        if actual != expected:
            raise SystemExit(
                f"Unexpected tools for role={role}. Missing={sorted(expected - actual)} "
                f"Unexpected={sorted(actual - expected)}"
            )

        print(
            f"PASS role={role}: MCP {protocol_version}; "
            f"server={server_info.get('name')}; tools={','.join(sorted(actual))}"
        )

    # Full synthetic workflow across distinct, real MCP stdio client connections.
    case_id = "DEMO-CASE-001"
    message = "CI synthetic verification update. This message is never sent externally."
    idempotency_key = "ci-mcp-lifecycle-20270101-001"

    prepared_result = inspector_request(
        "operator",
        "ci-operator",
        "tools/call",
        tool_name="prepare_customer_update",
        tool_args={
            "case_id": case_id,
            "message": message,
            "idempotency_key": idempotency_key,
        },
    )
    prepared = tool_value(prepared_result)
    require(isinstance(prepared, dict), f"Unexpected prepare payload: {prepared!r}")
    action = prepared.get("action", {})
    action_id = action.get("action_id")
    require(bool(action_id), f"Prepare returned no action_id: {prepared!r}")
    require(action.get("state") == "PENDING_APPROVAL", f"Action did not start pending: {action!r}")
    print(f"PASS operator prepared synthetic action {action_id} as PENDING_APPROVAL.")

    # Execution before approval must be rejected by the MCP tool itself.
    blocked = inspector_request(
        "operator",
        "ci-operator",
        "tools/call",
        tool_name="execute_approved_action",
        tool_args={"action_id": action_id},
        expect_tool_error=True,
    )
    blocked_text = json.dumps(blocked, default=str)
    require("Only APPROVED actions can be executed" in blocked_text, f"Unexpected pre-approval rejection: {blocked_text}")
    print("PASS execution before approval was rejected by the MCP server.")

    # Attempting approval with the preparer's same actor identity must be rejected.
    self_approval = inspector_request(
        "approver",
        "ci-operator",
        "tools/call",
        tool_name="approve_action",
        tool_args={"action_id": action_id, "approval_note": "Negative maker-checker test."},
        expect_tool_error=True,
    )
    self_approval_text = json.dumps(self_approval, default=str)
    require("preparer cannot approve" in self_approval_text, f"Unexpected self-approval rejection: {self_approval_text}")
    print("PASS maker-checker blocked approval by the original preparer identity.")

    # A genuinely distinct approver process/actor approves the pending action.
    approval_result = inspector_request(
        "approver",
        "ci-approver",
        "tools/call",
        tool_name="approve_action",
        tool_args={"action_id": action_id, "approval_note": "CI verified the synthetic request."},
    )
    approved = tool_value(approval_result)
    require(isinstance(approved, dict) and approved.get("state") == "APPROVED", f"Approval failed: {approved!r}")
    require(approved.get("approved_by") == "ci-approver", f"Wrong approver recorded: {approved!r}")
    print("PASS separate approver approved the action.")

    # An actor cannot execute an action they themselves approved.
    same_actor_execute = inspector_request(
        "operator",
        "ci-approver",
        "tools/call",
        tool_name="execute_approved_action",
        tool_args={"action_id": action_id},
        expect_tool_error=True,
    )
    same_actor_text = json.dumps(same_actor_execute, default=str)
    require("other than the approver" in same_actor_text, f"Unexpected executor-separation rejection: {same_actor_text}")
    print("PASS executor separation blocked the approver from executing their own approval.")

    executed_result = inspector_request(
        "operator",
        "ci-operator",
        "tools/call",
        tool_name="execute_approved_action",
        tool_args={"action_id": action_id},
    )
    executed = tool_value(executed_result)
    require(isinstance(executed, dict), f"Unexpected execution payload: {executed!r}")
    require(executed.get("state") == "EXECUTED", f"Action did not execute: {executed!r}")
    require(executed.get("external_delivery") is False, f"External delivery was not disabled: {executed!r}")
    outbox_id = executed.get("outbox_id")
    require(bool(outbox_id), f"No sandbox outbox ID returned: {executed!r}")
    print(f"PASS operator staged action {action_id} to local outbox {outbox_id}; external_delivery=false.")

    outbox_result = inspector_request(
        "operator",
        "ci-operator",
        "tools/call",
        tool_name="get_demo_outbox",
        tool_args={},
    )
    outbox = tool_value(outbox_result)
    require(isinstance(outbox, list), f"Unexpected outbox payload: {outbox!r}")
    matching = [row for row in outbox if isinstance(row, dict) and row.get("outbox_id") == outbox_id]
    require(len(matching) == 1, f"Expected exactly one matching outbox row: {outbox!r}")
    require(matching[0].get("message") == message, f"Outbox message mismatch: {matching[0]!r}")
    print("PASS operator read back exactly one matching local sandbox outbox row.")

    audit_result = inspector_request(
        "operator",
        "ci-operator",
        "tools/call",
        tool_name="verify_audit_chain",
        tool_args={},
    )
    audit = tool_value(audit_result)
    require(isinstance(audit, dict) and audit.get("valid") is True, f"Audit chain did not verify: {audit!r}")
    print(f"PASS audit chain valid across {audit.get('checked_events')} events.")

    print("PASS: real MCP Inspector lifecycle completed across distinct operator/approver identities.")
    print("No external messages, payments or live customer integrations were used.")


if __name__ == "__main__":
    main()
