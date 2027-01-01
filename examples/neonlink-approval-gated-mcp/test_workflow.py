from __future__ import annotations

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workflow import PolicyError, WorkflowStore


class WorkflowPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = WorkflowStore(Path(self.tmp.name) / "demo.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def prepare(self):
        return self.store.prepare_customer_update(
            "DEMO-CASE-001",
            "We are reviewing your payment and will share an update shortly.",
            "idem-demo-001",
            "operator-1",
            "operator",
        )["action"]["action_id"]

    def test_happy_path_requires_distinct_approver_and_stages_outbox(self):
        action_id = self.prepare()
        with self.assertRaises(PolicyError):
            self.store.approve_action(action_id, "Looks good", "operator-1", "approver")
        approved = self.store.approve_action(action_id, "Reviewed wording", "reviewer-1", "approver")
        self.assertEqual(approved["state"], "APPROVED")
        result = self.store.execute_approved_action(action_id, "operator-1", "operator")
        self.assertFalse(result["external_delivery"])
        self.assertEqual(result["state"], "EXECUTED")
        self.assertEqual(len(self.store.get_outbox("operator-1", "operator")), 1)

    def test_duplicate_idempotency_key_does_not_create_second_action(self):
        first = self.store.prepare_customer_update(
            "DEMO-CASE-001", "Review underway", "same-key", "operator-1", "operator"
        )
        second = self.store.prepare_customer_update(
            "DEMO-CASE-001", "Review underway", "same-key", "operator-1", "operator"
        )
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["action"]["action_id"], second["action"]["action_id"])

    def test_reusing_key_with_changed_payload_is_rejected(self):
        self.store.prepare_customer_update(
            "DEMO-CASE-001", "Original message", "same-payload-key", "operator-1", "operator"
        )
        with self.assertRaisesRegex(PolicyError, "different request"):
            self.store.prepare_customer_update(
                "DEMO-CASE-001", "Changed message", "same-payload-key", "operator-2", "operator"
            )

    def test_same_key_on_different_case_is_scoped_separately(self):
        with self.store._session() as conn:
            from workflow import utc_now
            stamp = utc_now()
            conn.execute(
                """INSERT INTO cases
                   (case_id, merchant, payment_reference, amount_minor, currency,
                    status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?)""",
                ("DEMO-CASE-002", "Synthetic Merchant Two", "PAY-DEMO-SECOND", 5000, "USD", stamp, stamp),
            )
        first = self.store.prepare_customer_update(
            "DEMO-CASE-001", "Review payment one", "case-scoped-key", "operator-1", "operator"
        )
        second = self.store.prepare_customer_update(
            "DEMO-CASE-002", "Review payment two", "case-scoped-key", "operator-1", "operator"
        )
        self.assertFalse(first["duplicate"])
        self.assertFalse(second["duplicate"])
        self.assertNotEqual(first["action"]["action_id"], second["action"]["action_id"])

    def test_unapproved_action_cannot_execute(self):
        action_id = self.prepare()
        with self.assertRaises(PolicyError):
            self.store.execute_approved_action(action_id, "operator-1", "operator")

    def test_approver_cannot_execute_own_approved_action(self):
        action_id = self.prepare()
        self.store.approve_action(action_id, "Approved", "reviewer-1", "approver")
        with self.assertRaises(PolicyError):
            self.store.execute_approved_action(action_id, "reviewer-1", "operator")

    def test_pause_blocks_preparation_and_execution(self):
        action_id = self.prepare()
        self.store.approve_action(action_id, "Approved", "reviewer-1", "approver")
        self.store.set_paused(True, "Incident drill", "admin-1", "admin")
        with self.assertRaises(PolicyError):
            self.store.execute_approved_action(action_id, "operator-1", "operator")
        with self.assertRaises(PolicyError):
            self.store.prepare_customer_update(
                "DEMO-CASE-001", "Another update", "second-key", "operator-1", "operator"
            )

    def test_role_cannot_read_outbox_without_operator_permission(self):
        with self.assertRaises(PolicyError):
            self.store.get_outbox("reader-1", "reader")

    def test_audit_hash_chain_verifies(self):
        action_id = self.prepare()
        self.store.approve_action(action_id, "Reviewed", "reviewer-1", "approver")
        self.store.execute_approved_action(action_id, "operator-1", "operator")
        verification = self.store.verify_audit_chain("reader-1", "reader")
        self.assertTrue(verification["valid"])
        self.assertEqual(verification["checked_events"], 3)

    def test_audit_tampering_is_detected(self):
        self.prepare()
        with self.store._session() as conn:
            conn.execute("UPDATE audit_log SET details_json = ? WHERE seq = 1", ('{"forged":true}',))
        verification = self.store.verify_audit_chain("reader-1", "reader")
        self.assertFalse(verification["valid"])
        self.assertEqual(verification["failed_at_sequence"], 1)

    def test_repeated_execution_cannot_duplicate_outbox(self):
        action_id = self.prepare()
        self.store.approve_action(action_id, "Reviewed", "reviewer-1", "approver")
        self.store.execute_approved_action(action_id, "operator-1", "operator")
        with self.assertRaises(PolicyError):
            self.store.execute_approved_action(action_id, "operator-1", "operator")
        self.assertEqual(len(self.store.get_outbox("operator-1", "operator")), 1)

    def test_concurrent_duplicate_preparation_creates_one_action(self):
        def submit(actor):
            return self.store.prepare_customer_update(
                "DEMO-CASE-001", "Review underway", "concurrent-same-key", actor, "operator"
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, ["operator-1", "operator-2", "operator-3", "operator-4"]))
        action_ids = {item["action"]["action_id"] for item in results}
        self.assertEqual(len(action_ids), 1)
        self.assertEqual(sum(not item["duplicate"] for item in results), 1)
        self.assertTrue(self.store.verify_audit_chain("reader-1", "reader")["valid"])

    def test_admin_can_resume_after_pause(self):
        self.store.set_paused(True, "Incident drill", "admin-1", "admin")
        self.store.set_paused(False, "Incident cleared", "admin-1", "admin")
        prepared = self.store.prepare_customer_update(
            "DEMO-CASE-001", "Review underway", "resume-test", "operator-1", "operator"
        )
        self.assertFalse(prepared["duplicate"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
