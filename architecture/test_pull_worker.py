"""Unit tests for the outbound-only pull worker prototype."""
import json
import unittest
import urllib.error
import urllib.request

import pull_worker


class PullWorkerTest(unittest.TestCase):
    def test_pull_execute_submit_and_duplicate_rejected(self):
        coord = pull_worker.PullCoordinator()
        server = pull_worker.start_coordinator_server(coord)
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            coord.enqueue({"job_id": "pull-j1", "prompt": "capital of France"})

            worked = pull_worker.run_pull_worker_once(url, "sparkle", lambda j: "Paris")
            self.assertTrue(worked)
            self.assertEqual(coord.get_result("pull-j1"), {
                "job_id": "pull-j1", "worker_id": "sparkle", "output": "Paris",
            })

            # Empty queue returns False without error.
            self.assertFalse(pull_worker.run_pull_worker_once(url, "sparkle", lambda j: "Paris"))

            # Duplicate result submission is rejected with HTTP 409.
            dup = json.dumps({"job_id": "pull-j1", "worker_id": "chuck", "output": "Berlin"}).encode("utf-8")
            req = urllib.request.Request(f"{url}/result", data=dup, headers={"Content-Type": "application/json"}, method="POST")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 409)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
