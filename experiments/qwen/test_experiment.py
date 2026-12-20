"""Small offline tests. No model server, virtual machine or SSH connection is started."""
import copy
import json
from pathlib import Path
import unittest

import compare
import guest
import verify


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(verify.ARCHIVE.read_text())
        self.paired = self.report["runs"]["two_hosts"]
        self.france = self.paired["trials"]["France"]

    def test_original_bytes_and_arithmetic(self):
        self.assertEqual(compare.digest(verify.ARCHIVE), verify.ARCHIVE_DIGEST)
        verify.audit(self.report)

    def test_memory_belongs_to_exactly_twelve_workers(self):
        self.paired["peak_kibibytes"].pop()
        with self.assertRaises(RuntimeError):
            verify.audit(self.report)

    def test_same_words_different_scores(self):
        self.france["score_digests"][-1] = "0" * 64
        with self.assertRaises(RuntimeError):
            verify.audit(self.report)

    def test_wrong_word_despite_success_flag(self):
        self.france["tokens"][-1] += 1
        with self.assertRaises(RuntimeError):
            verify.audit(self.report)

    def test_changes_to_timing_or_scope(self):
        for field, value in (("first_seconds", -2), ("decode_tokens_per_second", 800)):
            modified = copy.deepcopy(self.report)
            modified["runs"]["two_hosts"]["trials"]["France"][field] = value
            with self.assertRaises(RuntimeError):
                verify.audit(modified)
        self.report["chain"] = "confirmed"
        with self.assertRaises(RuntimeError):
            verify.audit(self.report)

    def test_missing_trial_and_duplicate_layer(self):
        for mutation in ("missing", "duplicate", "shard", "topology"):
            modified = copy.deepcopy(self.report)
            if mutation == "missing":
                del modified["runs"]["two_hosts"]["trials"]["France"]
            if mutation == "duplicate":
                modified["shards"][1]["begin"] = 0
            if mutation == "shard":
                modified["shards"][2]["bytes"] -= 1
            if mutation == "topology":
                modified["runs"]["two_hosts"]["hosts"] = 12
            with self.assertRaises(RuntimeError):
                verify.audit(modified)

    def test_rejects_unrecognized_model(self):
        self.report["weights"] = "0" * 64
        with self.assertRaises(RuntimeError):
            verify.audit(self.report)

    def test_no_silent_replay_after_pipe_loss(self):
        import os
        reader, writer = os.pipe()
        os.close(writer)
        with os.fdopen(reader, "rb") as pipe, self.assertRaises(RuntimeError):
            compare.read_exact(pipe, 2)

    def test_guest_has_no_network_disk_or_restart(self):
        command = guest.guest_command(Path("/bundle"), "kernel", "boot-archive")
        self.assertEqual(command[command.index("-nic")+1], "none")
        self.assertEqual(command[command.index("-smp")+1], "1")
        self.assertIn("-no-reboot", command)
        self.assertFalse(set(command) & {"-hda", "-drive", "-daemonize", "-netdev"})

    def test_bounded_peer_unit_with_fixed_host_checks(self):
        import argparse
        options = argparse.Namespace(peer="peer", identity=verify.ARCHIVE, worker=verify.ARCHIVE)
        command = compare.remote_command(options, self.report["shards"][6])
        self.assertIn("StrictHostKeyChecking=yes", command)
        for limit in ("MemoryMax=768M", "CPUQuota=100%", "RuntimeMaxSec=180s", "MemorySwapMax=0"):
            self.assertIn(limit, command[-1])
        options.peer = "-oProxyCommand=unwanted"
        with self.assertRaises(RuntimeError):
            compare.remote_command(options, self.report["shards"][6])


if __name__ == "__main__":
    unittest.main()
