"""Auto-Organ topology builder for HelixLLM Phase 3.

Consumes `helixllm:node-profile:v1` snapshots, clusters low-RTT peers into
Organs, and assigns physical shards based on SIMD compatibility, safe memory
budget (respecting proof-server reservations), and free disk.
"""
from collections import defaultdict
import math


def cluster_organs(
    profiles: list[dict],
    max_rtt_ms: float = 10.0,
    *,
    pairwise: bool = False,
    require_bidirectional: bool = False,
) -> list[list[str]]:
    """Group nodes whose measured TCP RTT is <= max_rtt_ms.

    When `require_bidirectional=True`, both A->B and B->A must be measured
    <= max_rtt_ms. When `pairwise=True`, every pair inside a group must have
    an edge (clique), rather than only transitive reachability.
    """
    by_id = {p["node_id"]: p for p in profiles}
    directed: dict[str, set[str]] = defaultdict(set)
    for p in profiles:
        src = p["node_id"]
        for peer, rtt in (p.get("peer_rtt_ms") or {}).items():
            if peer in by_id and peer != src and rtt is not None and rtt <= max_rtt_ms:
                directed[src].add(peer)

    adj: dict[str, set[str]] = defaultdict(set)
    for src, peers in directed.items():
        for peer in peers:
            if not require_bidirectional or src in directed.get(peer, ()):
                adj[src].add(peer)
                adj[peer].add(src)

    visited: set[str] = set()
    organs: list[list[str]] = []
    for node_id in sorted(by_id):
        if node_id in visited:
            continue
        if pairwise:
            group = [node_id]
            for cand in sorted(adj[node_id] - visited):
                if all(member in adj[cand] for member in group):
                    group.append(cand)
            visited.update(group)
            organs.append(sorted(group))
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


def _exact_place(
    capacities: dict[str, int],
    disk_mib: dict[str, int] | None,
    ordered_specs: list[tuple[dict, int]],
) -> dict[int, str] | None:
    """Small-instance exact backtracking placement fallback."""
    node_ids = sorted(capacities, key=lambda nid: (-capacities[nid], nid))
    rem = dict(capacities)
    rem_disk = dict(disk_mib) if disk_mib is not None else None
    chosen: dict[int, str] = {}

    def dfs(idx: int) -> bool:
        if idx == len(ordered_specs):
            return True
        _, need_mib = ordered_specs[idx]
        for nid in node_ids:
            if rem[nid] < need_mib:
                continue
            if rem_disk is not None and rem_disk[nid] < need_mib:
                continue
            rem[nid] -= need_mib
            if rem_disk is not None:
                rem_disk[nid] -= need_mib
            chosen[idx] = nid
            if dfs(idx + 1):
                return True
            del chosen[idx]
            rem[nid] += need_mib
            if rem_disk is not None:
                rem_disk[nid] += need_mib
        return False

    return chosen if dfs(0) else None


def assign_shards(
    profiles: list[dict],
    shard_specs: list[dict],
    *,
    required_role: str = "haswell-shard-worker",
    require_disk: bool = False,
    exact_fallback: bool = True,
) -> dict:
    """Assign each physical shard to an eligible node with enough safe RAM/disk.

    Uses conservative integer rounding (floor for capacity, ceil for demand)
    so fractional MiB demands can never be truncated to fit. Falls back to
    exact backtracking for small instances when greedy leaves a shard unplaced.
    """
    capacities = {p["node_id"]: math.floor(p["safe_shard_budget_mib"]) for p in profiles}
    disk_mib: dict[str, int] | None = None
    if require_disk:
        disk_mib = {
            p["node_id"]: math.floor(float(p.get("free_disk_gib", 0)) * 1024)
            for p in profiles
        }
    eligible = [p for p in profiles if required_role in p.get("eligible_roles", [])]
    if not eligible:
        raise RuntimeError(f"No node eligible for role {required_role!r}")

    ordered_specs = [
        (spec, math.ceil(spec["mib"]))
        for spec in sorted(shard_specs, key=lambda s: -math.ceil(s["mib"]))
    ]
    remaining_mib = dict(capacities)
    remaining_disk = dict(disk_mib) if disk_mib is not None else None
    assignments = []
    for spec, need_mib in ordered_specs:
        candidates = [
            p for p in eligible
            if remaining_mib[p["node_id"]] >= need_mib
            and (remaining_disk is None or remaining_disk[p["node_id"]] >= need_mib)
        ]
        if not candidates:
            assignments.append({
                "file": spec["file"],
                "layers": spec["layers"],
                "mib": spec["mib"],
                "host": None,
                "reason": f"no eligible node has >= {need_mib} MiB safe headroom",
            })
            continue
        chosen = max(candidates, key=lambda p: (remaining_mib[p["node_id"]], p["node_id"]))
        nid = chosen["node_id"]
        remaining_mib[nid] -= need_mib
        if remaining_disk is not None:
            remaining_disk[nid] -= need_mib
        assignments.append({
            "file": spec["file"],
            "layers": spec["layers"],
            "mib": spec["mib"],
            "host": nid,
            "remaining_safe_mib": remaining_mib[nid],
        })

    if exact_fallback and any(a["host"] is None for a in assignments) and len(ordered_specs) <= 12 and len(eligible) <= 8:
        elig_caps = {p["node_id"]: capacities[p["node_id"]] for p in eligible}
        elig_disk = {p["node_id"]: disk_mib[p["node_id"]] for p in eligible} if disk_mib is not None else None
        solved = _exact_place(elig_caps, elig_disk, ordered_specs)
        if solved is not None:
            remaining_mib = dict(elig_caps)
            assignments = []
            for idx, (spec, need_mib) in enumerate(ordered_specs):
                nid = solved[idx]
                remaining_mib[nid] -= need_mib
                assignments.append({
                    "file": spec["file"],
                    "layers": spec["layers"],
                    "mib": spec["mib"],
                    "host": nid,
                    "remaining_safe_mib": remaining_mib[nid],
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
