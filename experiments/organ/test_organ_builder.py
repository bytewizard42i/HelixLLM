"""Unit tests for Phase 3 passive profiler and auto-Organ topology builder."""
import unittest

import organ_builder


class OrganBuilderTest(unittest.TestCase):
    def _profiles(self):
        return [
            {
                "node_id": "penelope",
                "safe_shard_budget_mib": 24000,
                "peer_rtt_ms": {"chuck": 2.1, "terry": 1.8, "mauricio": 45.0},
                "eligible_roles": ["haswell-shard-worker", "observer-auditor-voter"],
            },
            {
                "node_id": "chuck",
                "safe_shard_budget_mib": 27000,
                "peer_rtt_ms": {"penelope": 2.1, "terry": 2.4},
                "eligible_roles": ["haswell-shard-worker", "observer-auditor-voter"],
            },
            {
                "node_id": "terry",
                "safe_shard_budget_mib": 1200,
                "peer_rtt_ms": {"penelope": 1.8},
                "eligible_roles": ["haswell-shard-worker", "observer-auditor-voter"],
            },
            {
                "node_id": "sparkle",
                "safe_shard_budget_mib": 11000,
                "peer_rtt_ms": {"penelope": 4.9},
                "eligible_roles": ["sandybridge-worker", "observer-auditor-voter"],
            },
            {
                "node_id": "mauricio",
                "safe_shard_budget_mib": 16000,
                "peer_rtt_ms": {"penelope": 45.0},
                "eligible_roles": ["haswell-shard-worker", "observer-auditor-voter"],
            },
        ]

    def test_clusters_low_rtt_lan_separately_from_wan_node(self):
        organs = organ_builder.cluster_organs(self._profiles(), max_rtt_ms=10.0)
        self.assertEqual(organs, [["chuck", "penelope", "sparkle", "terry"], ["mauricio"]])

    def test_assign_shards_respects_simd_and_safe_budget(self):
        shards = [
            {"file": "shard-0.bin", "layers": [0, 12], "mib": 995.5},
            {"file": "shard-1.bin", "layers": [12, 24], "mib": 676.4},
            {"file": "shard-2.bin", "layers": [24, 36], "mib": 1008.4},
        ]
        topo = organ_builder.assign_shards(self._profiles(), shards)
        self.assertTrue(topo["all_shards_placed"])
        hosts = {a["host"] for a in topo["assignments"]}
        self.assertNotIn("sparkle", hosts)  # Sandy Bridge excluded from Haswell AVX2 role.
        self.assertIn("sparkle", topo["dedicated_observers"])


if __name__ == "__main__":
    unittest.main()
