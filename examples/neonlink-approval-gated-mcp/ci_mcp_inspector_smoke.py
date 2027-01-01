"""Verify the real MCP stdio handshake and role-scoped tool catalog with MCP Inspector CLI.

This deliberately performs discovery only. It uses synthetic process identities and
never invokes a mutating tool or external integration.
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


def inspector_request(role: str, actor: str, method: str) -> dict:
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
        "--format",
        "json",
    ]
    if method == "tools/list":
        command.insert(-2, "--strict")

    completed = subprocess.run(
        command,
        cwd=Path(__file__).resolve().parent,
        env=os.environ.copy(),
        text=True,
        capture_output=True,
        timeout=240,
        check=False,
    )
    if completed.returncode != 0:
        print(f"\nInspector failed for role={role}, method={method}.", file=sys.stderr)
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
    return payload.get("result", payload)


def main() -> None:
    db_path = Path(os.environ["DEMO_DB_PATH"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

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

    print("PASS: real MCP Inspector initialize + strict tools/list completed for all four roles.")
    print("No mutating tools were called; no external messages, payments or integrations were used.")


if __name__ == "__main__":
    main()
