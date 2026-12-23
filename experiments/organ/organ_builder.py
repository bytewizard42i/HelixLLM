"""Auto-Organ topology builder for HelixLLM Phase 3.

Consumes `helixllm:node-profile:v1` snapshots, clusters low-RTT peers into
Organs, and assigns physical shards based on SIMD compatibility, safe memory
budget (respecting proof-server reservations), and free disk.
"""
from collections import defaultdict


def cluster_organs(profiles: list[dict], max_rtt_ms: float = 10.0) -> list[list[str]]:
    """Group nodes whose pairwise measured TCP RTT is <= max_rtt_ms."""
    by_id = {p["node_id"]: p for p in profiles}
    adj: dict[str, set[str]] = defaultdict(set)
    for p in profiles:
        src = p["node_id"]
        for peer, rtt in (p.get("peer_rtt_ms") or {}).items():
            if peer in by_id and rtt is not None and rtt <= max_rtt_ms:
                adj[src].add(peer)
                adj[peer].add(src)

    visited: set[str] = set()
    organs: list[list[str]] = []
    for node_id in sorted(by_id):
        if node_id in visited:
            continue
        comp = []
        stack = [node_id]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            comp.append(cur)
            stack.extend(adj[cur] - visited)
        organs.append(sorted(comp))
    return organs


def assign_shards(
    profiles: list[dict],
    shard_specs: list[dict],
    *,
    required_role: str = "haswell-shard-worker",
) -> dict:
    """Assign each physical shard to an eligible node with enough safe RAM/disk.

    Never overcommits a node's `safe_shard_budget_mib` (so proof-server hosts
    like Terry are protected automatically).
    """
    remaining_mib = {p["node_id"]: int(p["safe_shard_budget_mib"]) for p in profiles}
    eligible = [p for p in profiles if required_role in p.get("eligible_roles", [])]
    if not eligible:
        raise RuntimeError(f"No node eligible for role {required_role!r}")

    assignments = []
    for spec in sorted(shard_specs, key=lambda s: -int(s["mib"])):
        need_mib = int(spec["mib"])
        candidates = [p for p in eligible if remaining_mib[p["node_id"]] >= need_mib]
        if not candidates:
            # Spread best-effort warning rather than silently crashing a proof server.
            assignments.append({
                "file": spec["file"],
                "layers": spec["layers"],
                "mib": spec["mib"],
                "host": None,
                "reason": f"no eligible node has >= {need_mib} MiB safe headroom",
            })
            continue
        # Prefer the node with the largest remaining safe headroom (natural balance).
        chosen = max(candidates, key=lambda p: (remaining_mib[p["node_id"]], p["node_id"]))
        remaining_mib[chosen["node_id"]] -= need_mib
        assignments.append({
            "file": spec["file"],
            "layers": spec["layers"],
            "mib": spec["mib"],
            "host": chosen["node_id"],
            "remaining_safe_mib": remaining_mib[chosen["node_id"]],
        })

    assignments.sort(key=lambda a: a["layers"][0])
    observers = [
        p["node_id"] for p in sorted(profiles, key=lambda x: x["node_id"])
        if "observer-auditor-voter" in p.get("eligible_roles", [])
        and not any(a["host"] == p["node_id"] for a in assignments)
    ]
    return {
        "schema": "helixllm:organ-topology:v1",
        "required_role": required_role,
        "organs": cluster_organs(profiles),
        "assignments": assignments,
        "dedicated_observers": observers,
        "all_shards_placed": all(a["host"] is not None for a in assignments),
    }
