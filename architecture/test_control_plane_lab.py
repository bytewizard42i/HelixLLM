"""Unit tests exercising all 6 Track A control-plane exit criteria."""
import unittest

from control_plane_lab import ControlPlane

SUPERNODES = ["penelope", "chuck", "sparkle"]
QUORUM = {"penelope", "chuck"}
MINORITY = {"penelope"}


class ControlPlaneLabTest(unittest.TestCase):
    def test_enrollment_and_fenced_lease_rejects_stale_term(self):
        cp = ControlPlane(SUPERNODES)
        cp.enroll("w1", online_voters=QUORUM)
        stale_lease = cp.issue_lease("j1", "w1", now=100, ttl=60, online_voters=QUORUM)
        cp.elect_new_term(online_voters=QUORUM)
        self.assertFalse(cp.accept_receipt("j1", "w1", "r1", stale_lease.fencing_token, now=110))
        fresh_lease = cp.issue_lease("j1", "w1", now=110, ttl=60, online_voters=QUORUM)
        self.assertGreater(fresh_lease.fencing_token, stale_lease.fencing_token)
        self.assertTrue(cp.accept_receipt("j1", "w1", "r2", fresh_lease.fencing_token, now=120))

    def test_minority_cannot_issue_leases_or_enroll(self):
        cp = ControlPlane(SUPERNODES)
        with self.assertRaisesRegex(RuntimeError, "no 2-of-3 quorum"):
            cp.enroll("w1", online_voters=MINORITY)
        cp.enroll("w1", online_voters=QUORUM)
        with self.assertRaisesRegex(RuntimeError, "no 2-of-3 quorum"):
            cp.issue_lease("j1", "w1", now=100, ttl=60, online_voters=MINORITY)

    def test_drain_blocks_new_leases(self):
        cp = ControlPlane(SUPERNODES)
        cp.enroll("w1", online_voters=QUORUM)
        cp.drain("w1")
        with self.assertRaisesRegex(ValueError, "draining"):
            cp.issue_lease("j1", "w1", now=100, ttl=60, online_voters=QUORUM)

    def test_duplicate_receipt_and_late_result_rejected(self):
        cp = ControlPlane(SUPERNODES)
        cp.enroll("w1", online_voters=QUORUM)
        l1 = cp.issue_lease("j1", "w1", now=100, ttl=30, online_voters=QUORUM)
        self.assertFalse(cp.accept_receipt("j1", "w1", "r-late", l1.fencing_token, now=130))
        l2 = cp.issue_lease("j1", "w1", now=131, ttl=30, online_voters=QUORUM)
        self.assertTrue(cp.accept_receipt("j1", "w1", "r-ok", l2.fencing_token, now=140))
        self.assertFalse(cp.accept_receipt("j1", "w1", "r-ok", l2.fencing_token, now=141))
        self.assertFalse(cp.accept_receipt("j1", "w1", "r-dup-job", l2.fencing_token, now=141))

    def test_replay_from_log_matches_checkpoint(self):
        cp = ControlPlane(SUPERNODES)
        cp.enroll("w1", online_voters=QUORUM)
        l1 = cp.issue_lease("j1", "w1", now=100, ttl=60, online_voters=QUORUM)
        self.assertTrue(cp.accept_receipt("j1", "w1", "r1", l1.fencing_token, now=110))
        rebuilt = ControlPlane.replay_from_log(SUPERNODES, cp.log)
        self.assertEqual(rebuilt.checkpoint_digest(), cp.checkpoint_digest())
        self.assertEqual(rebuilt.accepted_jobs, cp.accepted_jobs)


if __name__ == "__main__":
    unittest.main()
