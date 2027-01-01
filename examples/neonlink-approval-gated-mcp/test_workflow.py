import tempfile
import unittest
from pathlib import Path

from workflow import PolicyError, Store


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "demo.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def prepare(self, key="demo-key"):
        return self.store.prepare(
            "DEMO-CASE-001", "We are reviewing your payment.", key, "operator-1", "operator"
        )["action"]["action_id"]

    def test_approval_and_sandbox_execution(self):
        action = self.prepare()
        with self.assertRaises(PolicyError):
            self.store.approve(action, "reviewed", "operator-1", "approver")
        self.store.approve(action, "reviewed", "reviewer-1", "approver")
        result = self.store.execute(action, "operator-1", "operator")
        self.assertFalse(result["external_delivery"])
        self.assertEqual(result["state"], "EXECUTED")
        self.assertEqual(len(self.store.outbox("operator-1", "operator")), 1)

    def test_unapproved_execution_blocked(self):
        with self.assertRaises(PolicyError):
            self.store.execute(self.prepare(), "operator-1", "operator")

    def test_idempotency(self):
        self.prepare("same-key")
        duplicate = self.store.prepare(
            "DEMO-CASE-001", "Another message", "same-key", "operator-1", "operator"
        )
        self.assertTrue(duplicate["duplicate"])

    def test_kill_switch_blocks_execution(self):
        action = self.prepare()
        self.store.approve(action, "reviewed", "reviewer-1", "approver")
        self.store.pause(True, "Incident drill", "admin-1", "admin")
        with self.assertRaises(PolicyError):
            self.store.execute(action, "operator-1", "operator")

    def test_audit_chain(self):
        self.prepare()
        self.assertTrue(self.store.verify("reader-1", "reader")["valid"])


if __name__ == "__main__":
    unittest.main()
