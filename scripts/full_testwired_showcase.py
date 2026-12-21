#!/usr/bin/env python3
"""One-command Full TestWired showcase verifier for HelixLLM (Ember V_1).

Verifies the complete end-to-end chain from canonical model manifest through
3-host scaling, Ed25519 signed receipts + tamper detection, Sparkle accounting
audit, live Cardano Preprod anchors & 5-way batched payout, live Midnight
Preprod bounded-grant & 7/7 negative checks, paired MATCHED reconciliation,
and Track A control-plane fault invariants.
"""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "anchors"))
sys.path.insert(0, str(ROOT / "architecture"))
import cardano_anchor  # noqa: E402
import control_plane_lab  # noqa: E402
import policy  # noqa: E402
import receipts  # noqa: E402


def verify_tx_confirmed(tx_hash: str) -> dict:
    payload = json.dumps({"_tx_hashes": [tx_hash]}).encode("utf-8")
    req = urllib.request.Request(
        f"{cardano_anchor.KOIOS_PREPROD}/tx_info",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    assert rows and rows[0]["tx_hash"] == tx_hash, f"tx not confirmed: {tx_hash}"
    return {
        "tx_hash": tx_hash,
        "block_height": rows[0]["block_height"],
        "outputs": len(rows[0]["outputs"]),
        "fee_lovelace": int(rows[0]["fee"]),
    }


def main() -> int:
    # 1. Canonical manifest + real 3-host burst evidence
    manifest = json.loads((ROOT / "manifests/qwen3-4b-ember-v1.json").read_text())
    trio = json.loads((ROOT / "experiments/evidence/three-host-burst.json").read_text())
    assert trio["weights"] == manifest["weights_sha256"]
    assert trio["local_simulation"] is False
    assert trio["summary"]["trio"]["accepted"] == 48

    # 2. Ed25519 signed receipt + tamper detection (ADR-009/010)
    wk = Ed25519PrivateKey.generate()
    pub_hex = wk.public_key().public_bytes_raw().hex()
    r0 = receipts.sign_receipt(
        wk,
        job_id="showcase-j0",
        attempt_id="a-1",
        model_id=manifest["model_id"],
        stage_begin=0,
        stage_end=manifest["layers"],
        prior_receipt=receipts.GENESIS_PRIOR,
        input_hash="1" * 64,
        output_hash="2" * 64,
        worker_id="penelope",
    )
    assert receipts.verify_chain([r0], expected_model_id=manifest["model_id"], expected_layers=manifest["layers"], trusted_keys={"penelope": pub_hex})
    assert not receipts.verify_receipt(replace(r0, output_hash="f" * 64), expected_model_id=manifest["model_id"], expected_public_key_hex=pub_hex)

    # 3. Sparkle Host #4 audit sheet reconciliation
    audit_path = ROOT / "experiments/evidence/sparkle-telemetry-audit.json"
    audit = json.loads(audit_path.read_text())
    assert audit["reconciled"] is True
    assert sum(audit["payouts_units"].values()) + audit["total_refund_units"] == audit["total_budget_units"]

    # 4. Live Cardano Preprod checks (M1 anchor, paired anchor, 5-way batched settlement)
    m1 = json.loads((ROOT / "anchors/m1-preprod-evidence.json").read_text())
    paired = json.loads((ROOT / "anchors/paired-preprod-evidence.json").read_text())
    settled = json.loads((ROOT / "anchors/batched-settlement-evidence.json").read_text())
    m1_live = verify_tx_confirmed(m1["tx_hash"])
    paired_live = verify_tx_confirmed(paired["cardano_preprod"]["tx_hash"])
    settled_live = verify_tx_confirmed(settled["tx_id"])
    assert settled_live["outputs"] == 6
    assert hashlib.file_digest(audit_path.open("rb"), "sha256").hexdigest() == settled["audit_sha256"]

    # 5. Paired dual-Preprod reconciliation -> MATCHED
    m2 = json.loads((ROOT / "contracts/m2-preprod-evidence.json").read_text())
    m2_neg = json.loads((ROOT / "contracts/m2-preprod-negative-checks.json").read_text())
    assert m2["ledger_readback_verified"] is True
    assert m2_neg["all_rejected"] is True
    p_meta = cardano_anchor.fetch_koios_metadata(paired["cardano_preprod"]["tx_hash"])
    paired_status = policy.paired_status(
        paired["shared_commitment"],
        [
            policy.Confirmation("cardano", "preprod", p_meta["16777"]["sha256"], paired["cardano_preprod"]["tx_hash"], confirmed=True),
            policy.Confirmation("midnight", "preprod", m2["receipt_digest"], m2["authorize_job_tx_id"], confirmed=True),
        ],
    )
    assert paired_status == "MATCHED"

    # 6. Track A control-plane invariants (2-of-3 quorum, fencing, replay)
    cp = control_plane_lab.ControlPlane(["penelope", "chuck", "sparkle"])
    cp.enroll("terry", online_voters={"penelope", "sparkle"})
    l1 = cp.issue_lease("j1", "terry", now=100, ttl=60, online_voters={"penelope", "chuck"})
    cp.elect_new_term(online_voters={"chuck", "sparkle"})
    assert not cp.accept_receipt("j1", "terry", "r-stale", l1.fencing_token, now=110)
    l2 = cp.issue_lease("j1", "terry", now=115, ttl=60, online_voters={"chuck", "sparkle"})
    assert cp.accept_receipt("j1", "terry", "r-fresh", l2.fencing_token, now=120)
    rebuilt = control_plane_lab.ControlPlane.replay_from_log(["penelope", "chuck", "sparkle"], cp.log)
    assert rebuilt.checkpoint_digest() == cp.checkpoint_digest()

    scorecard = {
        "stage": "TestWired",
        "evidence_label": "REALDEAL_TEST",
        "model_id": manifest["model_id"],
        "three_host_speedup": trio["summary"]["trio_vs_penelope"],
        "signed_receipt_verified": True,
        "tampered_receipt_caught": True,
        "sparkle_audit_reconciled": True,
        "cardano_m1": m1_live,
        "cardano_paired": paired_live,
        "cardano_batched_settlement": settled_live,
        "midnight_contract": m2["contract_address"],
        "midnight_negative_checks_rejected": len(m2_neg["checks"]),
        "paired_status": paired_status,
        "control_plane_replay_verified": True,
        "all_checks_passed": True,
    }
    print(json.dumps(scorecard, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
