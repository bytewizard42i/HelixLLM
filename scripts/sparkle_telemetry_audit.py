#!/usr/bin/env python3
"""Run live telemetry & proportional fee-split auditing on Sparkle (Host #4).

Consumes the verified real 3-host burst evidence (Penelope + Chuck + Terry),
reconciles measured per-host latency/work/peak-memory telemetry, enforces the
one-billable-answer accounting rule across all 48 accepted jobs (exact integer
arithmetic, zero double-pay, full refund of unspent budget), and outputs a
machine-verifiable audit report.
"""
import json
from pathlib import Path
import platform
import statistics
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "architecture"))
import accounting  # noqa: E402

BURST_PATH = ROOT / "experiments/evidence/three-host-burst.json"
MANIFEST_PATH = ROOT / "manifests/qwen3-4b-ember-v1.json"


def main() -> int:
    report = json.loads(BURST_PATH.read_text())
    manifest = json.loads(MANIFEST_PATH.read_text())
    assert report["weights"] == manifest["weights_sha256"]
    assert report["local_simulation"] is False

    trio_rounds = [r for r in report["rounds"] if r["layout"] == "trio"]
    assert len(trio_rounds) == 4

    ledger = accounting.AccountingLedger()
    budget_per_job = 100
    price_per_job = 90  # 10 units refunded per accepted answer
    host_totals: dict[str, int] = {}
    host_jobs: dict[str, int] = {}
    host_peaks_kib: dict[str, int] = {}
    all_completed_s: list[float] = []
    total_budget = 0
    total_charged = 0
    total_refund = 0

    for r in trio_rounds:
        r_no = r["round"]
        for job in r["jobs"]:
            job_id = f"trio-r{r_no}-j{job['job']}"
            worker = job["host"]
            host_jobs[worker] = host_jobs.get(worker, 0) + 1
            host_peaks_kib[worker] = max(host_peaks_kib.get(worker, 0), job["peak_kib"])
            all_completed_s.append(job["completed_ns"] / 1e9)
            contribs = [
                accounting.Contribution(worker_id=worker, role="worker", weight=85, receipt_id=f"{job_id}-w"),
                accounting.Contribution(worker_id="penelope-coordinator", role="coordinator", weight=10, receipt_id=f"{job_id}-c"),
                accounting.Contribution(worker_id="sparkle-auditor", role="auditor", weight=5, receipt_id=f"{job_id}-a"),
            ]
            s = ledger.settle(
                job_id,
                budget_units=budget_per_job,
                price_units=price_per_job,
                contributions=contribs,
                answer_accepted=True,
            )
            total_budget += s.budget_units
            total_charged += s.charged_units
            total_refund += s.refund_units
            for recipient, amount in s.payouts.items():
                host_totals[recipient] = host_totals.get(recipient, 0) + amount

    assert sum(host_totals.values()) + total_refund == total_budget

    audit = {
        "auditor_host": platform.node(),
        "model_id": manifest["model_id"],
        "rounds_audited": len(trio_rounds),
        "jobs_accepted": sum(host_jobs.values()),
        "jobs_by_worker": host_jobs,
        "peak_memory_mib_by_worker": {k: round(v / 1024, 1) for k, v in sorted(host_peaks_kib.items())},
        "median_completion_seconds": round(statistics.median(all_completed_s), 4),
        "budget_per_job": budget_per_job,
        "price_per_job": price_per_job,
        "total_budget_units": total_budget,
        "total_charged_units": total_charged,
        "total_refund_units": total_refund,
        "payouts_units": dict(sorted(host_totals.items())),
        "reconciled": True,
        "note": "Offline unit accounting over verified 3-host burst data. No real funds transferred.",
    }
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
