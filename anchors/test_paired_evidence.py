"""Unit tests for paired Cardano + Midnight Preprod reconciliation."""
import json
from pathlib import Path
import sys
import unittest

import paired_evidence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "architecture"))
import policy  # noqa: E402


class PairedEvidenceTest(unittest.TestCase):
    def test_live_m1_and_m2_are_honestly_reconcile(self):
        m1 = json.loads((ROOT / "anchors/m1-preprod-evidence.json").read_text())
        m2 = json.loads((ROOT / "contracts/m2-preprod-evidence.json").read_text())
        result = paired_evidence.evaluate_current_pair(m1, m2)
        self.assertEqual(result["paired_status"], "RECONCILE")

    def test_shared_commitment_matches_pending_and_rejects_preview(self):
        digest = "a" * 64
        cardano = policy.Confirmation("cardano", "preprod", digest, "tx1", confirmed=True)
        midnight = policy.Confirmation("midnight", "preprod", digest, "tx2", confirmed=True)
        self.assertEqual(policy.paired_status(digest, [cardano, midnight]), "MATCHED")
        self.assertEqual(policy.paired_status(digest, [cardano]), "PENDING")
        bad_net = policy.Confirmation("midnight", "preview", digest, "tx2", confirmed=True)
        self.assertEqual(policy.paired_status(digest, [cardano, bad_net]), "REJECTED")


if __name__ == "__main__":
    unittest.main()
