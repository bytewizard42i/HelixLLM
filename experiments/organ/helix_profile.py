#!/usr/bin/env python3
"""Passive, zero-dependency node profiler for HelixLLM ('helix-profile').

Measures real sustained headroom (CPU, SIMD, available RAM, disk, uptime,
load average, and peer RTT latency) without trusting peak spec sheets.
Reserves OS safety margin AND detects local Midnight proof-server capacity
(port 6300) before advertising safe shard memory.

Safe for external collaborators (e.g., Mauricio): pure Python stdlib,
no sudo, no installs, no secrets read.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import statistics
import sys
import time
import urllib.request

OS_RESERVE_MIB = 4096
PROOF_SERVER_RESERVE_MIB = 14336  # 14 GiB cap for Proof or Bluff / Ledger 9 proving.


def read_meminfo() -> dict[str, int]:
    info: dict[str, int] = {}
    mem_path = Path("/proc/meminfo")
    if mem_path.is_file():
        for line in mem_path.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                info[parts[0].rstrip(":")] = int(parts[1]) // 1024  # MiB
    return info


def read_cpu_info() -> tuple[str, list[str]]:
    cpu_path = Path("/proc/cpuinfo")
    model = platform.processor() or "unknown"
    flags: set[str] = set()
    if cpu_path.is_file():
        for line in cpu_path.read_text().splitlines():
            if line.startswith("model name") and model in ("unknown", "x86_64", ""):
                model = line.split(":", 1)[1].strip()
            elif line.startswith("flags"):
                for tag in ("avx2", "avx", "sse4_2"):
                    if f" {tag} " in f" {line.split(':', 1)[1]} ":
                        flags.add(tag)
                break
    return model, sorted(flags)


def read_uptime() -> float:
    up = Path("/proc/uptime")
    if up.is_file():
        return round(float(up.read_text().split()[0]), 1)
    return 0.0


def proof_server_active() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:6300/ready", timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def tcp_rtt_ms(host: str, port: int = 22, samples: int = 3) -> float | None:
    timings = []
    for _ in range(samples):
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=2):
                timings.append((time.perf_counter() - t0) * 1000.0)
        except OSError:
            continue
    return round(statistics.median(timings), 2) if timings else None


def collect_profile(
    *,
    node_id: str | None = None,
    peers: dict[str, str] | None = None,
    extra_paths: list[str] | None = None,
    reserve_proof_mib: bool | None = None,
) -> dict:
    mem = read_meminfo()
    model, simd = read_cpu_info()
    ram_total = mem.get("MemTotal", 0)
    ram_avail = mem.get("MemAvailable", 0)
    swap_total = mem.get("SwapTotal", 0)
    swap_free = mem.get("SwapFree", 0)

    has_proof = proof_server_active() if reserve_proof_mib is None else reserve_proof_mib
    reserved_mib = OS_RESERVE_MIB + (PROOF_SERVER_RESERVE_MIB if has_proof else 0)
    safe_budget_mib = max(0, ram_total - reserved_mib)

    disks = {"/": round(shutil.disk_usage("/").free / (1024**3), 1)}
    for p in extra_paths or []:
        if Path(p).exists():
            disks[p] = round(shutil.disk_usage(p).free / (1024**3), 1)

    load1, load5, load15 = os.getloadavg() if hasattr(os, "getloadavg") else (0.0, 0.0, 0.0)
    rtt_ms = {name: tcp_rtt_ms(ip) for name, ip in (peers or {}).items()}

    roles = ["observer-auditor-voter"]
    if "avx2" in simd and safe_budget_mib >= 1024:
        roles.append("haswell-shard-worker")
    elif "avx" in simd and safe_budget_mib >= 1024:
        roles.append("sandybridge-worker")
    if ram_avail >= 4096:
        roles.append("coordinator-candidate")

    return {
        "schema": "helixllm:node-profile:v1",
        "node_id": node_id or platform.node(),
        "hostname": platform.node(),
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "cpu_threads": os.cpu_count() or 1,
        "cpu_model": model,
        "simd": simd,
        "ram_total_mib": ram_total,
        "ram_available_mib": ram_avail,
        "swap_total_mib": swap_total,
        "swap_free_mib": swap_free,
        "proof_server_detected": has_proof,
        "reserved_mib": reserved_mib,
        "safe_shard_budget_mib": safe_budget_mib,
        "disk_free_gib": disks,
        "load_avg": [round(load1, 2), round(load5, 2), round(load15, 2)],
        "uptime_seconds": read_uptime(),
        "peer_rtt_ms": rtt_ms,
        "eligible_roles": roles,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-id")
    parser.add_argument("--peer", action="append", default=[], help="name=ip (repeatable)")
    parser.add_argument("--disk", action="append", default=[], help="extra mount path to measure")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    peers = {}
    for entry in args.peer:
        if "=" not in entry:
            raise ValueError(f"Expected name=ip, got {entry!r}")
        name, ip = entry.split("=", 1)
        peers[name.strip()] = ip.strip()

    profile = collect_profile(node_id=args.node_id, peers=peers, extra_paths=args.disk)
    text = json.dumps(profile, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
