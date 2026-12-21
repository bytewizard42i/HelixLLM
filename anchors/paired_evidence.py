#!/usr/bin/env python3
"""Evaluate paired Cardano Preprod (M1) + Midnight Preprod (M2) evidence via policy.paired_status()."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "architecture"))
import policy  # noqa: E402

M1_PATH = ROOT / "anchors/m1-preprod-evidence.json"
M2_PATH = ROOT / "contracts/m2-preprod-evidence.json"


def evaluate_current_pair(m1: dict, m2: dict) -> dict:
    """Compare M1 and M2 commitments honestly using architecture/policy.paired_status()."""
    expected = m1["report_sha256"]
    observations = [
        policy.Confirmation(
            chain="cardano",
            network="preprod",
            commitment=m1["report_sha256"],
            transaction=m1["tx_hash"],
            confirmed=m1.get("verification", {}).get("original_result") == "MATCHED",
        ),
        policy.Confirmation(
            chain="midnight",
            network="preprod",
            commitment=m2["receipt_digest"],
            transaction=m2["authorize_job_tx_id"],
            confirmed=bool(m2.get("ledger_readback_verified")),
        ),
    ]
    return {
        "expected_commitment": expected,
        "cardano_commitment": m1["report_sha256"],
        "midnight_commitment": m2["receipt_digest"],
        "paired_status": policy.paired_status(expected, observations),
        "note": (
            "MATCHED requires one shared commitment on both Preprod chains. "
            "M1 anchored the historical two-host report while M2 recorded a separate "
            "authorization receipt, so RECONCILE is the expected honest result until "
            "a fresh paired run binds the same digest to both chains."
        ),
    }


def main() -> int:
    m1 = json.loads(M1_PATH.read_text())
    m2 = json.loads(M2_PATH.read_text())
    print(json.dumps(evaluate_current_pair(m1, m2), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
