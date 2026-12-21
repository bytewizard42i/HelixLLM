"""Unit tests for ADR-008 / ADR-012 offline resource accounting."""
import unittest

from accounting import AccountingLedger, Contribution


class AccountingTest(unittest.TestCase):
    def test_twelve_workers_share_one_billable_answer(self):
        ledger = AccountingLedger()
        contribs = [
            Contribution(worker_id=f"worker-{i:02d}", role="worker", weight=1, receipt_id=f"r-{i}")
            for i in range(12)
        ]
        s = ledger.settle("job-1", budget_units=100, price_units=80, contributions=contribs, answer_accepted=True)
        self.assertEqual(s.charged_units, 80)
        self.assertEqual(s.refund_units, 20)
        self.assertEqual(sum(s.payouts.values()) + s.refund_units, 100)
        self.assertEqual(len(s.payouts), 12)

    def test_duplicate_job_and_duplicate_receipt_rejected(self):
        ledger = AccountingLedger()
        c = [Contribution(worker_id="w1", role="worker", weight=10, receipt_id="r-unique")]
        ledger.settle("job-1", budget_units=50, price_units=50, contributions=c, answer_accepted=True)

        with self.assertRaisesRegex(ValueError, "job already settled"):
            ledger.settle("job-1", budget_units=50, price_units=50, contributions=c, answer_accepted=True)

        with self.assertRaisesRegex(ValueError, "duplicate receipt"):
            ledger.settle("job-2", budget_units=50, price_units=50, contributions=c, answer_accepted=True)

    def test_failed_attempt_charges_zero_and_refunds_all(self):
        ledger = AccountingLedger()
        s = ledger.settle("job-fail", budget_units=100, price_units=80, contributions=[], answer_accepted=False)
        self.assertEqual(s.charged_units, 0)
        self.assertEqual(s.refund_units, 100)
        self.assertEqual(s.payouts, {})

    def test_over_budget_rejected(self):
        ledger = AccountingLedger()
        c = [Contribution(worker_id="w1", role="worker", weight=1, receipt_id="r1")]
        with self.assertRaisesRegex(ValueError, "exceeds approved budget"):
            ledger.settle("job-over", budget_units=10, price_units=11, contributions=c, answer_accepted=True)

    def test_weighted_split_includes_coordinator_and_auditor(self):
        ledger = AccountingLedger()
        contribs = [
            Contribution(worker_id="worker-a", role="worker", weight=70, receipt_id="ra"),
            Contribution(worker_id="worker-b", role="worker", weight=20, receipt_id="rb"),
            Contribution(worker_id="coord-1", role="coordinator", weight=5, receipt_id="rc"),
            Contribution(worker_id="auditor-1", role="auditor", weight=5, receipt_id="rd"),
        ]
        s = ledger.settle("job-w", budget_units=1000, price_units=1000, contributions=contribs, answer_accepted=True)
        self.assertEqual(s.payouts, {"worker-a": 700, "worker-b": 200, "coord-1": 50, "auditor-1": 50})
        self.assertEqual(s.refund_units, 0)


if __name__ == "__main__":
    unittest.main()
