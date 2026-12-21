"""Unit tests for the separate two-host full-model burst verifier."""
import copy
import unittest

import two_host_burst


class TwoHostBurstTest(unittest.TestCase):
    def test_simulated_report_verifies_and_is_labeled(self):
        report = two_host_burst.make_simulated_report()
        summary = two_host_burst.summarize_report(report)
        self.assertTrue(summary["local_simulation"])
        self.assertEqual(summary["host_a_alone"]["accepted"], 48)
        self.assertEqual(summary["host_b_alone"]["accepted"], 48)
        self.assertEqual(summary["pair"]["accepted"], 48)
        self.assertEqual(summary["pair"]["work_by_host"], {"host_a": 24, "host_b": 24})
        self.assertGreater(summary["pair_vs_faster_single"], 1.0)

    def test_rejects_duplicate_accepted_job_even_with_distinct_attempt(self):
        report = two_host_burst.make_simulated_report()
        bad = copy.deepcopy(report)
        bad["rounds"][0]["jobs"][1]["job"] = 0
        bad["rounds"][0]["jobs"][1]["attempt"] = "retry-attempt-distinct"
        with self.assertRaisesRegex(RuntimeError, "Duplicate accepted job ID"):
            two_host_burst.summarize_report(bad)

    def test_rejects_pair_round_completed_by_single_host(self):
        report = two_host_burst.make_simulated_report()
        bad = copy.deepcopy(report)
        pair_round = next(r for r in bad["rounds"] if r["layout"] == "pair")
        for job in pair_round["jobs"]:
            job["host"] = "host_a"
        with self.assertRaisesRegex(RuntimeError, "did not complete work on all required hosts"):
            two_host_burst.summarize_report(bad)

    def test_rejects_wrong_answer_digest(self):
        report = two_host_burst.make_simulated_report()
        bad = copy.deepcopy(report)
        bad["rounds"][0]["jobs"][0]["answer"] = "0" * 64
        with self.assertRaisesRegex(RuntimeError, "Answer/score digest mismatch"):
            two_host_burst.summarize_report(bad)


if __name__ == "__main__":
    unittest.main()
