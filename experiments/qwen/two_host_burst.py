#!/usr/bin/env python3
"""Separate two-host full-model burst verifier and dispatch scheduler.

Preserves burst.py (single-host verifier) unchanged. Reuses its fixtures,
reference answer digests, and exact-match rules across three layouts:
  - host_a_alone
  - host_b_alone
  - pair (both full-model hosts sharing the same 12-request queue)

Tracks unique `job` IDs separately from `attempt` IDs so retries never create
duplicate accepted or billable completions. Supports offline verification and
local simulation (explicitly labeled `local_simulation: true`).
"""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys

import burst
import compare
from compare import check

LAYOUT_NAMES = ("host_a_alone", "host_b_alone", "pair")
REQUIRED_HOSTS = {
    "host_a_alone": {"host_a"},
    "host_b_alone": {"host_b"},
    "pair": {"host_a", "host_b"},
}


def validate_round(record: dict, expected_answers: dict[str, str], expected_hosts: set[str]) -> dict:
    """Validate one round of 12 queued jobs and return summary metrics."""
    layout = record.get("layout")
    check(layout in LAYOUT_NAMES, f"Unknown layout: {layout!r}")
    round_no = record.get("round")
    check(type(round_no) is int and 0 <= round_no < burst.ROUNDS, "Invalid round index.")

    jobs = record.get("jobs")
    check(isinstance(jobs, list) and len(jobs) == burst.JOBS, "Expected exactly 12 accepted jobs.")

    seen_jobs: set[int] = set()
    seen_attempts: set[str] = set()
    per_host: dict[str, int] = {}
    completion_times: list[float] = []
    retries = 0
    network_bytes = 0
    expected_fixtures = burst.work(round_no)

    for entry in jobs:
        job_id = entry.get("job")
        attempt_id = entry.get("attempt")
        host = entry.get("host")
        fixture = entry.get("fixture")
        answer = entry.get("answer")
        completed_ns = entry.get("completed_ns")
        attempt_count = entry.get("attempts", 1)
        tx_bytes = entry.get("network_bytes", 0)

        check(type(job_id) is int and 0 <= job_id < burst.JOBS, "Invalid job ID.")
        check(job_id not in seen_jobs, f"Duplicate accepted job ID: {job_id}")
        seen_jobs.add(job_id)

        check(isinstance(attempt_id, str) and bool(attempt_id), "Missing attempt ID.")
        check(attempt_id not in seen_attempts, f"Duplicate attempt ID: {attempt_id}")
        seen_attempts.add(attempt_id)

        check(fixture == expected_fixtures[job_id], f"Fixture mismatch for job {job_id}.")
        check(answer == expected_answers[fixture], f"Answer/score digest mismatch for job {job_id}.")
        check(host in expected_hosts, f"Unexpected host {host!r} for layout {layout}.")
        check(type(completed_ns) is int and completed_ns > 0, "Invalid completion timestamp.")
        check(type(attempt_count) is int and attempt_count >= 1, "Invalid attempt count.")
        check(type(tx_bytes) is int and tx_bytes >= 0, "Invalid network_bytes.")

        per_host[host] = per_host.get(host, 0) + 1
        completion_times.append(completed_ns / 1e9)
        retries += attempt_count - 1
        network_bytes += tx_bytes

    check(seen_jobs == set(range(burst.JOBS)), "Missing job IDs in round.")
    check(set(per_host.keys()) == expected_hosts,
          f"Layout {layout} did not complete work on all required hosts: {sorted(per_host)}")

    batch_wall_s = max(completion_times)
    return {
        "layout": layout,
        "round": round_no,
        "accepted": len(jobs),
        "batch_seconds": batch_wall_s,
        "completion_seconds": completion_times,
        "per_host": per_host,
        "retries": retries,
        "network_bytes": network_bytes,
    }


def summarize_report(report: dict) -> dict:
    """Verify full two-host burst report and compute metrics per layout."""
    check(isinstance(report, dict), "Report must be a JSON object.")
    check(report.get("model") == "qwen3:4b", "Unexpected model.")
    check(report.get("weights") == compare.MODEL, "Unexpected model weights digest.")
    check(report.get("libraries") == compare.LIBRARIES, "Unexpected numerical libraries.")
    check(type(report.get("local_simulation")) is bool, "local_simulation flag must be boolean.")

    expected_answers = burst.reference()
    rounds = report.get("rounds")
    check(isinstance(rounds, list) and len(rounds) == len(LAYOUT_NAMES) * burst.ROUNDS,
          "Expected 4 rounds for each of host_a_alone, host_b_alone, and pair.")

    grouped: dict[str, list[dict]] = {name: [] for name in LAYOUT_NAMES}
    seen_pairs: set[tuple[str, int]] = set()
    for record in rounds:
        layout = record.get("layout")
        check(layout in REQUIRED_HOSTS, f"Invalid layout: {layout!r}")
        key = (layout, record.get("round"))
        check(key not in seen_pairs, f"Duplicate round record: {key}")
        seen_pairs.add(key)
        grouped[layout].append(validate_round(record, expected_answers, REQUIRED_HOSTS[layout]))

    metrics: dict[str, dict] = {}
    for layout in LAYOUT_NAMES:
        items = grouped[layout]
        check(len(items) == burst.ROUNDS, f"Missing rounds for {layout}.")
        total_accepted = sum(i["accepted"] for i in items)
        total_wall = sum(i["batch_seconds"] for i in items)
        all_times = sorted(t for i in items for t in i["completion_seconds"])
        p95_idx = max(0, math.ceil(0.95 * len(all_times)) - 1)
        host_totals: dict[str, int] = {}
        for item in items:
            for h, cnt in item["per_host"].items():
                host_totals[h] = host_totals.get(h, 0) + cnt
        metrics[layout] = {
            "accepted": total_accepted,
            "correct_answers_per_second": round(total_accepted / total_wall, 4),
            "tokens_per_second": round((total_accepted * compare.STEPS) / total_wall, 4),
            "median_batch_seconds": round(statistics.median(i["batch_seconds"] for i in items), 4),
            "p95_request_seconds": round(all_times[p95_idx], 4),
            "retries": sum(i["retries"] for i in items),
            "network_bytes": sum(i["network_bytes"] for i in items),
            "work_by_host": host_totals,
        }

    faster_single = max(metrics["host_a_alone"]["tokens_per_second"],
                        metrics["host_b_alone"]["tokens_per_second"])
    metrics["pair_vs_faster_single"] = round(metrics["pair"]["tokens_per_second"] / faster_single, 4)
    metrics["local_simulation"] = report["local_simulation"]
    return metrics


def make_simulated_report() -> dict:
    """Create a synthetic, explicitly labeled local_simulation report for verifier testing."""
    expected_answers = burst.reference()
    rounds = []
    for round_no in range(burst.ROUNDS):
        fixtures = burst.work(round_no)
        for layout in LAYOUT_NAMES:
            jobs = []
            for job_id, fixture in enumerate(fixtures):
                if layout == "host_a_alone":
                    host = "host_a"
                    ns = int((job_id + 1) * 700_000_000)
                    tx_bytes = 0
                elif layout == "host_b_alone":
                    host = "host_b"
                    ns = int((job_id + 1) * 900_000_000)
                    tx_bytes = 0
                else:
                    host = "host_a" if job_id % 2 == 0 else "host_b"
                    ns = int((job_id // 2 + 1) * 750_000_000)
                    tx_bytes = 1024 if host == "host_b" else 0
                jobs.append({
                    "job": job_id,
                    "attempt": f"{layout}-r{round_no}-j{job_id}-a1",
                    "attempts": 1,
                    "host": host,
                    "fixture": fixture,
                    "answer": expected_answers[fixture],
                    "completed_ns": ns,
                    "network_bytes": tx_bytes,
                })
            rounds.append({"layout": layout, "round": round_no, "jobs": jobs})
    return {
        "model": "qwen3:4b",
        "weights": compare.MODEL,
        "libraries": compare.LIBRARIES,
        "local_simulation": True,
        "rounds": rounds,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    ver = sub.add_parser("verify", help="Verify a two-host burst evidence JSON file")
    ver.add_argument("report", type=Path)

    sim = sub.add_parser("simulate", help="Write a clearly labeled local_simulation fixture report")
    sim.add_argument("output", type=Path)

    args = parser.parse_args()
    if args.cmd == "simulate":
        report = make_simulated_report()
        with args.output.open("x") as fh:
            json.dump(report, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print(json.dumps(summarize_report(report), indent=2))
        return 0

    report = json.loads(args.report.read_text())
    print(json.dumps(summarize_report(report), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
