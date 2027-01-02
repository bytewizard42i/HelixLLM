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

    def test_exact_fallback_places_7_5_3_on_8_and_7(self):
        profiles = [
            {"node_id": "a", "safe_shard_budget_mib": 8, "eligible_roles": ["haswell-shard-worker"]},
            {"node_id": "b", "safe_shard_budget_mib": 7, "eligible_roles": ["haswell-shard-worker"]},
        ]
        shards = [
            {"file": "s0.bin", "layers": [0, 1], "mib": 7},
            {"file": "s1.bin", "layers": [1, 2], "mib": 5},
            {"file": "s2.bin", "layers": [2, 3], "mib": 3},
        ]
        topo = organ_builder.assign_shards(profiles, shards)
        self.assertTrue(topo["all_shards_placed"])
        used = {"a": 0, "b": 0}
        for item in topo["assignments"]:
            used[item["host"]] += item["mib"]
        self.assertLessEqual(used["a"], 8)
        self.assertLessEqual(used["b"], 7)

    def test_fractional_demand_uses_conservative_rounding(self):
        profiles = [
            {"node_id": "a", "safe_shard_budget_mib": 1, "eligible_roles": ["haswell-shard-worker"]},
        ]
        shards = [{"file": "s0.bin", "layers": [0, 1], "mib": 1.9}]
        topo = organ_builder.assign_shards(profiles, shards)
        self.assertFalse(topo["all_shards_placed"])

    def test_pairwise_and_bidirectional_clustering(self):
        chain = [
            {"node_id": "a", "peer_rtt_ms": {"b": 2.0, "c": 50.0}},
            {"node_id": "b", "peer_rtt_ms": {"a": 2.0, "c": 2.0}},
            {"node_id": "c", "peer_rtt_ms": {"b": 2.0, "a": 50.0}},
        ]
        self.assertEqual(organ_builder.cluster_organs(chain, max_rtt_ms=10.0, pairwise=True), [["a", "b"], ["c"]])
        asym = [
            {"node_id": "a", "peer_rtt_ms": {"b": 2.0}},
            {"node_id": "b", "peer_rtt_ms": {"a": 50.0}},
        ]
        self.assertEqual(organ_builder.cluster_organs(asym, max_rtt_ms=10.0, require_bidirectional=True), [["a"], ["b"]])

    def test_require_disk_rejects_zero_free_disk(self):
        profiles = [
            {"node_id": "a", "safe_shard_budget_mib": 8000, "free_disk_gib": 0, "eligible_roles": ["haswell-shard-worker"]},
        ]
        shards = [{"file": "s0.bin", "layers": [0, 1], "mib": 1000}]
        self.assertFalse(organ_builder.assign_shards(profiles, shards, require_disk=True)["all_shards_placed"])
        self.assertTrue(organ_builder.assign_shards(profiles, shards, require_disk=False)["all_shards_placed"])


if __name__ == "__main__":
    unittest.main()
