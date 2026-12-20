"""Offline regression tests for queue accounting. No model processes are started."""
import unittest

import burst


def make_trial(round_number, name):
    copies, stages = burst.LAYOUTS[name]
    records = [dict(job=i, route=i % copies, fixture=country, answer=country,
                    completed_ns=(i+1) * 1_000_000_000)
               for i, country in enumerate(burst.work(round_number))]
    return dict(round=round_number, layout=name, peaks_kib=[[100]*stages for _ in range(copies)],
                jobs=records)


class BurstTests(unittest.TestCase):
    def test_recorded_bursts(self):
        import json
        path = burst.ARCHIVE.parent.parent / "evidence" / "penelope-burst.json"
        self.assertEqual(burst.compare.digest(path),
                         "9a70aa4d49b0b6ad50ecafb44a279ec465f24d65cfe46b657ecd8da9460b5141")
        report = json.loads(path.read_bytes())
        baseline = json.loads(burst.ARCHIVE.read_bytes())
        self.assertEqual(report["worker"], baseline["worker"])
        summary = burst.summarize(report)
        self.assertEqual(sum(item["accepted"] for item in summary.values()), 192)
        self.assertAlmostEqual(summary["replicas_4"]["tokens_per_second"], 14.2296)
        self.assertAlmostEqual(summary["single"]["tokens_per_second"], 5.6544)

    def setUp(self):
        self.expected = {name: name for name in burst.compare.PROMPTS}

    def test_balanced_order(self):
        for position in range(burst.ROUNDS):
            self.assertEqual({burst.order(r)[position] for r in range(burst.ROUNDS)},
                             set(burst.LAYOUTS))

    def test_one_completion_per_request(self):
        from unittest.mock import patch
        trials = [make_trial(r, layout) for r in range(burst.ROUNDS) for layout in burst.order(r)]
        report = dict(physical_hosts=1, reference=burst.ARCHIVE_DIGEST, model=burst.compare.MODEL,
                      libraries=burst.compare.LIBRARIES, runs=trials)
        with patch.object(burst, "reference", return_value=self.expected):
            for summary in burst.summarize(report).values():
                self.assertEqual(summary["accepted"], 48)
                self.assertEqual(summary["median_batch_seconds"], 12)
                self.assertEqual(summary["tokens_per_second"], 4)
            report["runs"].pop()
            with self.assertRaises(RuntimeError):
                burst.summarize(report)

    def test_missing_duplicate_or_changed_work_rejected(self):
        for change in (dict(job=1), dict(answer="wrong"), dict(route=40), dict(completed_ns=0)):
            case = make_trial(0, "replicas_4")
            case["jobs"][0].update(change)
            with self.assertRaises(RuntimeError):
                burst.checked_times(case, self.expected)
        case = make_trial(0, "stages_12")
        case["jobs"].pop()
        with self.assertRaises(RuntimeError):
            burst.checked_times(case, self.expected)

    def test_same_token_different_scores(self):
        first = dict(tokens=[2]*4, score_digests=["a"]*4)
        other = dict(tokens=[2]*4, score_digests=["a"]*3+["b"])
        self.assertNotEqual(burst.answer_digest(first), burst.answer_digest(other))


if __name__ == "__main__":
    unittest.main()
