"""Verify role-based tool registration without pretending to test MCP transport.

A tiny host stub captures decorators. Actual protocol compatibility is checked
separately by launching the installed official MCP SDK and using Inspector.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

SERVER_PATH = Path(__file__).with_name("server.py")
COMMON = {
    "list_cases", "get_case", "get_workflow_status", "get_audit_log", "verify_audit_chain"
}
EXPECTED = {
    "reader": COMMON,
    "operator": COMMON | {"prepare_customer_update", "execute_approved_action", "get_demo_outbox"},
    "approver": COMMON | {"approve_action"},
    "admin": COMMON | {
        "prepare_customer_update", "execute_approved_action", "get_demo_outbox",
        "approve_action", "pause_automation", "resume_automation",
    },
}


class FakeMCPServer:
    def __init__(self, name, instructions=None):
        self.name = name
        self.instructions = instructions
        self.tools = {}

    def tool(self):
        def decorator(function):
            self.tools[function.__name__] = function
            return function
        return decorator

    def run(self):
        raise AssertionError("Transport must not start during registration tests")


class ServerSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def load_for_role(self, role: str, actor: str):
        fake_mcp = types.ModuleType("mcp")
        fake_mcp.__path__ = []
        fake_server = types.ModuleType("mcp.server")
        fake_server.MCPServer = FakeMCPServer
        fake_mcp.server = fake_server
        env = {
            "DEMO_ROLE": role,
            "DEMO_ACTOR": actor,
            "DEMO_DB_PATH": str(Path(self.tmp.name) / f"{role}.sqlite3"),
        }
        spec = importlib.util.spec_from_file_location(f"demo_server_{role}", SERVER_PATH)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"mcp": fake_mcp, "mcp.server": fake_server}), patch.dict(os.environ, env, clear=False):
            spec.loader.exec_module(module)
        return module.mcp.tools

    def test_role_tool_surfaces_are_least_privilege(self):
        for role, expected in EXPECTED.items():
            with self.subTest(role=role):
                tools = self.load_for_role(role, f"{role}-actor")
                self.assertEqual(set(tools), expected)

    def test_missing_role_fails_closed(self):
        fake_mcp = types.ModuleType("mcp")
        fake_mcp.__path__ = []
        fake_server = types.ModuleType("mcp.server")
        fake_server.MCPServer = FakeMCPServer
        fake_mcp.server = fake_server
        spec = importlib.util.spec_from_file_location("demo_server_missing_role", SERVER_PATH)
        module = importlib.util.module_from_spec(spec)
        env = {
            "DEMO_ROLE": "",
            "DEMO_ACTOR": "operator-1",
            "DEMO_DB_PATH": str(Path(self.tmp.name) / "bad.sqlite3"),
        }
        with patch.dict(sys.modules, {"mcp": fake_mcp, "mcp.server": fake_server}), patch.dict(os.environ, env, clear=False):
            with self.assertRaisesRegex(RuntimeError, "DEMO_ROLE must be explicitly set"):
                spec.loader.exec_module(module)


if __name__ == "__main__":
    unittest.main(verbosity=2)
